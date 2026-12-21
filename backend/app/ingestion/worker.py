"""Database-backed job queue processed by one background thread.

Assumes a single API process (startup re-queues jobs left "running" by a crash).
"""

import logging
import threading

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_engine
from ..models import (
    DocStatus,
    DocType,
    Document,
    DocumentPage,
    JobStatus,
    ProcessingJob,
    TypeSource,
)
from ..storage import document_path
from .classifier import classify, detect_exam_year
from .parser import parse_pdf

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
ACTIVE = (JobStatus.queued, JobStatus.running)


class NoTextError(Exception):
    """A failure whose message is safe to show the user."""


def enqueue(db: Session, document: Document) -> None:
    """Queue a document unless a job is already waiting or running. Caller commits."""
    active = db.scalar(
        select(ProcessingJob.id).where(
            ProcessingJob.document_id == document.id, ProcessingJob.status.in_(ACTIVE)
        )
    )
    if active:
        return
    document.status = DocStatus.uploaded
    document.error = None
    db.add(ProcessingJob(document_id=document.id))


def recover() -> None:
    """Run once at startup."""
    with Session(get_engine()) as db:
        for job in db.scalars(
            select(ProcessingJob).where(ProcessingJob.status == JobStatus.running)
        ):
            if job.attempts < MAX_ATTEMPTS:
                job.status = JobStatus.queued
            else:
                # It has repeatedly taken the process down; stop retrying.
                job.status = JobStatus.failed
                document = db.get(Document, job.document_id)
                document.status = DocStatus.failed
                document.error = "Processing was interrupted repeatedly."
        db.flush()
        # Documents uploaded before processing existed have no job yet.
        without_job = select(Document).where(
            Document.status == DocStatus.uploaded,
            ~select(ProcessingJob.id).where(ProcessingJob.document_id == Document.id).exists(),
        )
        for document in db.scalars(without_job):
            enqueue(db, document)
        db.commit()


def _claim(db: Session) -> ProcessingJob | None:
    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.status == JobStatus.queued)
        .order_by(ProcessingJob.created_at)
        .limit(1)
    )
    if job is None:
        return None
    claimed = db.execute(
        update(ProcessingJob)
        .where(ProcessingJob.id == job.id, ProcessingJob.status == JobStatus.queued)
        .values(status=JobStatus.running, attempts=ProcessingJob.attempts + 1)
    )
    if claimed.rowcount != 1:
        db.rollback()
        return None
    db.get(Document, job.document_id).status = DocStatus.processing
    db.commit()
    return job


def _process(db: Session, document_id: str) -> None:
    document = db.get(Document, document_id)
    content = document_path(document.user_id, document.id).read_bytes()
    db.commit()  # do not hold a transaction open while parsing

    parsed = parse_pdf(content, get_settings().max_ocr_pages)
    full_text = "\n".join(p.text for p in parsed.pages)
    if not full_text.strip():
        raise NoTextError("No text could be extracted from this PDF, even with OCR.")

    # Re-read: the user may have changed or deleted the document meanwhile.
    document = db.get(Document, document_id, populate_existing=True)
    if document is None:
        return
    db.execute(delete(DocumentPage).where(DocumentPage.document_id == document.id))
    db.add_all(
        DocumentPage(
            document_id=document.id,
            user_id=document.user_id,
            page_number=page.number,
            text=page.text.replace("\x00", ""),  # PostgreSQL rejects NUL in text
            ocr_used=page.ocr_used,
        )
        for page in parsed.pages
    )
    if document.type_source != TypeSource.user:
        document.doc_type = classify(full_text)
        document.type_source = (
            TypeSource.none if document.doc_type == DocType.unclassified else TypeSource.auto
        )
    if document.year is None and document.doc_type == DocType.question_paper:
        document.year = detect_exam_year(parsed.pages[0].text)
    document.ocr_pages = sum(p.ocr_used for p in parsed.pages)
    document.error = " ".join(parsed.warnings)[:500] or None
    document.status = DocStatus.processed


def run_next_job() -> bool:
    """Process one queued job. Returns False when the queue is empty."""
    with Session(get_engine()) as db:
        job = _claim(db)
        if job is None:
            return False
        job_id, document_id = job.id, job.document_id
        try:
            _process(db, document_id)
            db.execute(
                update(ProcessingJob)
                .where(ProcessingJob.id == job_id)
                .values(status=JobStatus.done)
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            log.exception("processing document %s failed", document_id)
            message = (
                str(exc) if isinstance(exc, NoTextError) else "The PDF could not be processed."
            )
            db.execute(
                update(ProcessingJob)
                .where(ProcessingJob.id == job_id)
                .values(status=JobStatus.failed, error=f"{type(exc).__name__}: {exc}"[:1000])
            )
            db.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(status=DocStatus.failed, error=message)
            )
            db.commit()
    return True


class Worker:
    def __init__(self, poll_seconds: float = 1.0):
        self._poll = poll_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="ingestion-worker", daemon=True)

    def start(self) -> None:
        recover()
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                busy = run_next_job()
            except Exception:
                log.exception("worker loop error")
                busy = False
            if not busy:
                self._stop.wait(self._poll)
