"""Database-backed job queue processed by one background thread.

Assumes a single API process (startup re-queues jobs left "running" by a crash).
"""

import logging
import threading

from sqlalchemy import delete, event, or_, select, update
from sqlalchemy.orm import Session

from .. import llm
from ..analysis import service as analysis
from ..config import get_settings
from ..db import get_engine
from ..extraction import service as extraction
from ..models import (
    AnalysisRun,
    DocStatus,
    DocType,
    Document,
    DocumentPage,
    ExtractionStatus,
    JobKind,
    JobStatus,
    ProcessingJob,
    TypeSource,
)
from ..rag import indexer
from ..storage import document_path
from .classifier import classify, detect_exam_year
from .parser import parse_pdf

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
ACTIVE = (JobStatus.queued, JobStatus.running)
# Set when work is committed, so the worker need not keep asking the database.
wake = threading.Event()


@event.listens_for(Session, "after_flush")
def _note_new_work(session, _context):
    if any(isinstance(item, ProcessingJob | AnalysisRun) for item in session.new):
        session.info["has_work"] = True


@event.listens_for(Session, "after_commit")
def _wake_worker(session):
    if session.info.pop("has_work", False):
        wake.set()


class NoTextError(Exception):
    """A failure whose message is safe to show the user."""


def enqueue(db: Session, document: Document, kind: JobKind = JobKind.parse) -> None:
    """Queue work unless the same job is already waiting or running. Caller commits."""
    active = db.scalar(
        select(ProcessingJob.id).where(
            ProcessingJob.document_id == document.id,
            ProcessingJob.kind == kind,
            ProcessingJob.status.in_(ACTIVE),
        )
    )
    if active:
        return
    if kind == JobKind.parse:
        document.status = DocStatus.uploaded
        document.error = None
    elif kind == JobKind.extract:
        document.extraction_status = ExtractionStatus.queued
        document.extraction_error = None
    else:
        document.index_status = ExtractionStatus.queued
        document.index_error = None
    db.add(ProcessingJob(document_id=document.id, kind=kind))


def _set_state(db: Session, document_id: str, kind: JobKind, failed: str | None = None) -> None:
    """Mark a document's job as running, or as failed with a message."""
    if kind == JobKind.parse:
        values = {"status": DocStatus.failed if failed else DocStatus.processing}
        if failed:
            values["error"] = failed
    else:
        field = "extraction" if kind == JobKind.extract else "index"
        state = ExtractionStatus.failed if failed else ExtractionStatus.running
        values = {f"{field}_status": state, f"{field}_error": failed}
    db.execute(update(Document).where(Document.id == document_id).values(**values))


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
                message = "Processing was interrupted repeatedly."
                _set_state(db, job.document_id, job.kind, failed=message)
        db.execute(
            update(AnalysisRun)
            .where(AnalysisRun.status == ExtractionStatus.running)
            .values(status=ExtractionStatus.queued)
        )
        db.flush()
        # Documents uploaded before processing existed have no job yet.
        without_job = select(Document).where(
            Document.status == DocStatus.uploaded,
            ~select(ProcessingJob.id).where(ProcessingJob.document_id == Document.id).exists(),
        )
        for document in db.scalars(without_job):
            enqueue(db, document)
        # Likewise for documents parsed before extraction existed.
        not_extracted = select(Document).where(
            Document.status == DocStatus.processed,
            Document.doc_type.in_(extraction.EXTRACTABLE),
            Document.extraction_status == ExtractionStatus.none,
        )
        for document in db.scalars(not_extracted):
            enqueue(db, document, JobKind.extract)
        # Never indexed, or indexed with a different embedding model.
        model = get_settings().active_embedding_model
        stale = select(Document).where(
            Document.status == DocStatus.processed,
            Document.index_status != ExtractionStatus.failed,
            or_(Document.index_model.is_(None), Document.index_model != model),
        )
        for document in db.scalars(stale):
            enqueue(db, document, JobKind.index)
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
    _set_state(db, job.document_id, job.kind)
    db.commit()
    return job


def _process(db: Session, document_id: str) -> None:
    document = db.get(Document, document_id)
    content = document_path(document.user_id, document.id).read_bytes()
    db.commit()  # do not hold a transaction open while parsing

    parsed = parse_pdf(content, get_settings().max_ocr_pages)
    full_text = "\n".join(p.text for p in parsed.pages)
    if not full_text.strip():
        if get_settings().max_ocr_pages == 0:
            raise NoTextError(
                "No text found. Scanned PDFs are not supported on this server; "
                "upload a PDF with selectable text."
            )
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
    # The text changed, so anything extracted from the old text is stale.
    extraction.clear(db, document.id)
    document.extraction_status = ExtractionStatus.none
    document.extraction_error = None
    if document.doc_type in extraction.EXTRACTABLE:
        enqueue(db, document, JobKind.extract)
    enqueue(db, document, JobKind.index)


def _index(db: Session, document_id: str) -> None:
    indexer.index_document(db, document_id)
    document = db.get(Document, document_id)
    if document is not None:
        document.index_status = ExtractionStatus.done


def _extract(db: Session, document_id: str) -> None:
    extraction.extract(db, document_id, llm.get_llm())
    document = db.get(Document, document_id)
    if document is not None:
        done = document.doc_type in extraction.EXTRACTABLE
        document.extraction_status = ExtractionStatus.done if done else ExtractionStatus.none
        enqueue(db, document, JobKind.index)  # re-chunk along the new structure


def _run_next_analysis(db: Session) -> bool:
    run = db.scalar(
        select(AnalysisRun)
        .where(AnalysisRun.status == ExtractionStatus.queued)
        .order_by(AnalysisRun.created_at)
        .limit(1)
    )
    if run is None:
        return False
    run_id = run.id
    run.status = ExtractionStatus.running
    db.commit()
    try:
        analysis.run_analysis(db, run_id)
        state = {"status": ExtractionStatus.done}
    except Exception as exc:
        db.rollback()
        log.exception("analysis %s failed", run_id)
        safe = isinstance(exc, analysis.AnalysisError | llm.LLMError)
        message = str(exc) if safe else "The analysis failed. See the server log."
        state = {"status": ExtractionStatus.failed, "error": message[:500]}
    db.execute(update(AnalysisRun).where(AnalysisRun.id == run_id).values(**state))
    db.commit()
    return True


def run_next_job() -> bool:
    """Process one queued job. Returns False when the queue is empty."""
    with Session(get_engine()) as db:
        job = _claim(db)
        if job is None:
            # Analyses wait until documents are processed.
            return _run_next_analysis(db)
        job_id, document_id, kind = job.id, job.document_id, job.kind
        try:
            handlers = {
                JobKind.parse: _process,
                JobKind.extract: _extract,
                JobKind.index: _index,
            }
            handlers[kind](db, document_id)
            db.execute(
                update(ProcessingJob)
                .where(ProcessingJob.id == job_id)
                .values(status=JobStatus.done)
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            log.exception("%s of document %s failed", kind, document_id)
            safe = isinstance(exc, NoTextError | llm.LLMError)
            fallback = (
                "The document could not be indexed for search."
                if kind == JobKind.index
                else "The PDF could not be processed."
            )
            message = str(exc) if safe else fallback
            db.execute(
                update(ProcessingJob)
                .where(ProcessingJob.id == job_id)
                .values(status=JobStatus.failed, error=f"{type(exc).__name__}: {exc}"[:1000])
            )
            _set_state(db, document_id, kind, failed=message)
            db.commit()
    return True


class Worker:
    def __init__(self, idle_seconds: float):
        self._idle = idle_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="ingestion-worker", daemon=True)

    def start(self) -> None:
        recover()
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        wake.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        while not self._stop.is_set():
            # Cleared before looking, so work queued meanwhile is not missed.
            wake.clear()
            try:
                busy = run_next_job()
                wait = self._idle
            except Exception:
                log.exception("worker loop error")
                busy, wait = False, 30  # probably the database; try again soon
            if not busy:
                wake.wait(wait)
