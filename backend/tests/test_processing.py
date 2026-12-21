import pymupdf
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.ingestion import worker
from app.models import DocumentPage, JobKind, ProcessingJob

from .conftest import pdf_bytes
from .test_documents import upload

PAPER = (
    "End Semester Examination, May 2024\nTime: 3 Hours   Max. Marks: 70\n"
    "Answer any five questions.\nQ1. Explain AVL trees. (10)"
)


def run_all():
    while worker.run_next_job():
        pass


def only_document(client):
    [document] = client.get("/documents").json()
    return document


def count(model, *where):
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def test_upload_is_processed_and_classified(client):
    doc = upload(client, pdf_bytes(PAPER, pages=2)).json()
    assert doc["status"] == "uploaded"
    run_all()

    doc = only_document(client)
    assert (doc["status"], doc["doc_type"], doc["type_source"], doc["year"]) == (
        "processed",
        "question_paper",
        "auto",
        2024,
    )
    pages = client.get(f"/documents/{doc['id']}/pages").json()
    assert [p["page_number"] for p in pages] == [1, 2]
    assert "AVL trees" in pages[0]["text"]


def test_users_type_and_year_are_never_overwritten(client):
    doc = upload(client, pdf_bytes(PAPER), doc_type="study_material", year="2001").json()
    run_all()
    doc = only_document(client)
    assert (doc["doc_type"], doc["type_source"], doc["year"]) == ("study_material", "user", 2001)

    # Choosing "unclassified" hands the decision back to automatic classification.
    client.patch(f"/documents/{doc['id']}", json={"doc_type": "unclassified"})
    client.post(f"/documents/{doc['id']}/process")
    run_all()
    assert only_document(client)["doc_type"] == "question_paper"


def test_reprocess_replaces_pages_and_does_not_queue_twice(client):
    doc = upload(client, pdf_bytes(PAPER, pages=2)).json()
    run_all()
    for _ in range(2):
        assert client.post(f"/documents/{doc['id']}/process").status_code == 202
    assert count(ProcessingJob, ProcessingJob.kind == JobKind.parse) == 2
    run_all()
    assert count(DocumentPage) == 2


def test_failure_is_reported_and_can_be_retried(client, monkeypatch):
    def boom(*_args):
        raise RuntimeError("internal detail")

    doc = upload(client).json()
    with monkeypatch.context() as patched:
        patched.setattr(worker, "parse_pdf", boom)
        run_all()
    failed = only_document(client)
    assert failed["status"] == "failed"
    assert "internal detail" not in failed["error"]

    client.post(f"/documents/{doc['id']}/process")
    run_all()
    assert only_document(client)["status"] == "processed"


def test_pdf_without_any_text_fails_clearly(client):
    with pymupdf.open() as blank:
        blank.new_page()
        upload(client, blank.tobytes())
    run_all()
    assert "No text" in only_document(client)["error"]


def test_other_users_cannot_read_or_reprocess(client, make_client):
    doc = upload(client).json()
    run_all()
    eve = make_client("eve@example.com")
    assert eve.get(f"/documents/{doc['id']}/pages").status_code == 404
    assert eve.post(f"/documents/{doc['id']}/process").status_code == 404


def test_delete_removes_pages_and_jobs(client):
    doc = upload(client).json()
    run_all()
    client.delete(f"/documents/{doc['id']}")
    assert (count(DocumentPage), count(ProcessingJob)) == (0, 0)


def test_interrupted_job_is_retried_then_abandoned(client):
    upload(client)
    for attempt in range(1, worker.MAX_ATTEMPTS + 1):
        with Session(get_engine()) as db:
            assert worker._claim(db).attempts == attempt  # then the "process dies"
        worker.recover()
    assert only_document(client)["status"] == "failed"
    assert worker.run_next_job() is False


def test_background_thread_processes_uploads(client):
    upload(client)
    thread = worker.Worker(poll_seconds=0.05)
    thread.start()
    try:
        for _ in range(100):
            if only_document(client)["status"] == "processed":
                break
            thread._stop.wait(0.1)
    finally:
        thread.stop()
    assert only_document(client)["status"] == "processed"
