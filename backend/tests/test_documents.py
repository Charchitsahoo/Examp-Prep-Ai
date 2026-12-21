import pymupdf
import pytest

from app.config import get_settings

from .conftest import pdf_bytes


def upload(client, content=None, name="paper.pdf", **data):
    content = pdf_bytes() if content is None else content
    return client.post(
        "/documents/upload", files={"file": (name, content, "application/pdf")}, data=data
    )


def stored_files():
    return list(get_settings().storage_dir.rglob("*.pdf"))


def test_upload_list_download_delete(client):
    content = pdf_bytes(pages=3)
    created = upload(client, content, doc_type="question_paper", year="2024")
    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["page_count"], body["year"], body["status"]) == (3, 2024, "uploaded")
    assert [d["id"] for d in client.get("/documents").json()] == [body["id"]]
    assert client.get(f"/documents/{body['id']}/file").content == content

    assert client.delete(f"/documents/{body['id']}").status_code == 204
    assert client.get("/documents").json() == []
    assert stored_files() == []


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("notes.txt", b"hello", 415),
        ("fake.pdf", b"hello", 415),
        ("broken.pdf", b"%PDF-1.7 garbage", 422),
        ("huge.pdf", b"%PDF-" + b"0" * (1024 * 1024 + 10), 413),
        ("enormous.pdf", b"%PDF-" + b"0" * (3 * 1024 * 1024), 413),
    ],
)
def test_rejects_bad_files(client, name, content, status):
    assert upload(client, content, name).status_code == status
    assert stored_files() == []


def test_rejects_encrypted_pdf(client):
    content = pdf_bytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="own")
    assert upload(client, content).status_code == 422


def test_duplicate_is_rejected_per_user(client, make_client):
    content = pdf_bytes()
    assert upload(client, content).status_code == 201
    assert upload(client, content, "copy.pdf").status_code == 409
    assert upload(make_client("eve@example.com"), content).status_code == 201


def test_client_filename_cannot_escape_storage(client):
    body = upload(client, name="..\\..\\evil.pdf").json()
    assert body["filename"] == "evil.pdf"
    assert [p.stem for p in stored_files()] == [body["id"]]


def test_users_are_isolated(client, make_client):
    subject = client.post("/subjects", json={"name": "DSA"}).json()
    doc = upload(client, subject_id=subject["id"]).json()
    eve = make_client("eve@example.com")

    assert eve.get("/documents").json() == []
    assert eve.get("/subjects").json() == []
    assert eve.get(f"/documents/{doc['id']}/file").status_code == 404
    assert eve.patch(f"/documents/{doc['id']}", json={"year": 2020}).status_code == 404
    assert eve.delete(f"/documents/{doc['id']}").status_code == 404
    assert eve.delete(f"/subjects/{subject['id']}").status_code == 404
    assert upload(eve, subject_id=subject["id"]).status_code == 404


def test_correct_classification_and_keep_documents_of_deleted_subject(client):
    subject = client.post("/subjects", json={"name": "DSA", "code": "CS201"}).json()
    assert client.post("/subjects", json={"name": "DSA"}).status_code == 409
    doc = upload(client, subject_id=subject["id"]).json()

    patched = client.patch(f"/documents/{doc['id']}", json={"doc_type": "syllabus"}).json()
    assert (patched["doc_type"], patched["subject_id"]) == ("syllabus", subject["id"])
    assert client.patch(f"/documents/{doc['id']}", json={"doc_type": None}).status_code == 422

    assert client.delete(f"/subjects/{subject['id']}").status_code == 204
    assert client.get("/documents").json()[0]["subject_id"] is None


def test_dashboard_counts(client):
    client.post("/subjects", json={"name": "DSA"})
    upload(client, doc_type="question_paper")
    upload(client, pdf_bytes("other"), doc_type="syllabus")
    body = client.get("/dashboard").json()
    assert (body["total_documents"], body["question_papers"], body["subjects"]) == (2, 0, 1)
