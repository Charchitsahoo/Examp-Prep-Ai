import logging
import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..extraction import service as extraction
from ..ingestion.worker import enqueue
from ..models import (
    AnalysisRun,
    DocStatus,
    DocType,
    Document,
    DocumentPage,
    ExtractionStatus,
    JobKind,
    Subject,
    TypeSource,
    User,
    new_id,
)
from ..planning.service import preparation_progress
from ..rag.store import get_store
from ..ratelimit import GENERATE, UPLOAD
from ..schemas import DashboardOut, DocumentOut, DocumentPatch, PageOut
from ..security import current_user
from ..storage import document_path, read_pdf
from .subjects import owned_subject

router = APIRouter(tags=["documents"])
log = logging.getLogger(__name__)


def owned_document(db: Session, user: User, document_id: str) -> Document:
    document = db.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(404, "Document not found")
    return document


def clean_filename(name: str) -> str:
    """Display name only; storage paths never use it."""
    base = re.split(r"[\\/]", name)[-1]
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    return base if len(base) <= 255 else base[:251] + ".pdf"


@router.post(
    "/documents/upload", response_model=DocumentOut, status_code=201, dependencies=[UPLOAD]
)
def upload_document(
    file: UploadFile = File(...),
    doc_type: DocType = Form(DocType.unclassified),
    subject_id: str | None = Form(None),
    year: int | None = Form(None, ge=1950, le=2100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if subject_id:
        owned_subject(db, user, subject_id)
    content, digest, pages = read_pdf(file)

    duplicate = db.scalar(
        select(Document).where(Document.user_id == user.id, Document.sha256 == digest)
    )
    if duplicate:
        raise HTTPException(409, f"This PDF is already in your library as '{duplicate.filename}'")

    document = Document(
        id=new_id(),
        user_id=user.id,
        subject_id=subject_id or None,
        filename=clean_filename(file.filename or "document.pdf"),
        sha256=digest,
        size_bytes=len(content),
        page_count=pages,
        year=year,
        doc_type=doc_type,
        type_source=TypeSource.none if doc_type == DocType.unclassified else TypeSource.user,
    )
    path = document_path(user.id, document.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    db.add(document)
    try:
        db.flush()
        enqueue(db, document)
        db.commit()
    except IntegrityError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(409, "This PDF is already in your library") from exc
    except Exception:
        path.unlink(missing_ok=True)
        raise
    log.info("document %s uploaded (%d pages)", document.id, pages)
    return document


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    subject_id: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = select(Document).where(Document.user_id == user.id)
    if subject_id:
        query = query.where(Document.subject_id == subject_id)
    return db.scalars(query.order_by(Document.created_at.desc())).all()


@router.get("/documents/{document_id}/file")
def download_document(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    document = owned_document(db, user, document_id)
    path = document_path(user.id, document.id)
    if not path.is_file():
        raise HTTPException(404, "Stored file is missing")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=document.filename,
        content_disposition_type="inline",
    )


@router.patch("/documents/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: str,
    body: DocumentPatch,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    document = owned_document(db, user, document_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("subject_id"):
        owned_subject(db, user, changes["subject_id"])
    if "doc_type" in changes and changes["doc_type"] is None:
        raise HTTPException(422, "doc_type cannot be empty")
    previous_type = document.doc_type
    for field, value in changes.items():
        setattr(document, field, value)
    if "doc_type" in changes:
        unset = document.doc_type == DocType.unclassified
        document.type_source = TypeSource.none if unset else TypeSource.user
    if document.doc_type != previous_type:
        extraction.clear(db, document.id)
        document.extraction_status = ExtractionStatus.none
        document.extraction_error = None
        if document.status == DocStatus.processed and document.doc_type in extraction.EXTRACTABLE:
            enqueue(db, document, JobKind.extract)
        if document.status == DocStatus.processed:
            enqueue(db, document, JobKind.index)
    db.commit()
    return document


@router.post(
    "/documents/{document_id}/process",
    response_model=DocumentOut,
    status_code=202,
    dependencies=[GENERATE],
)
def process_document(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """(Re)extract a document's text. Does nothing if it is already queued or running."""
    document = owned_document(db, user, document_id)
    enqueue(db, document)
    db.commit()
    return document


@router.post(
    "/documents/{document_id}/extract",
    response_model=DocumentOut,
    status_code=202,
    dependencies=[GENERATE],
)
def extract_document(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """(Re)run syllabus or question extraction without re-reading the PDF."""
    document = owned_document(db, user, document_id)
    if document.status != DocStatus.processed:
        raise HTTPException(409, "The document has not been processed yet")
    if document.doc_type not in extraction.EXTRACTABLE:
        raise HTTPException(409, "Only syllabi and question papers can be analysed")
    enqueue(db, document, JobKind.extract)
    db.commit()
    return document


@router.get("/documents/{document_id}/pages", response_model=list[PageOut])
def document_pages(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    document = owned_document(db, user, document_id)
    query = select(DocumentPage).where(
        DocumentPage.document_id == document.id, DocumentPage.user_id == user.id
    )
    return db.scalars(query.order_by(DocumentPage.page_number)).all()


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    document = owned_document(db, user, document_id)
    path = document_path(user.id, document.id)
    db.delete(document)
    db.commit()
    path.unlink(missing_ok=True)
    try:
        get_store().delete_document(document_id)
    except Exception:
        # Searches filter by the database, so leftover vectors are never returned.
        log.exception("could not remove vectors of document %s", document_id)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = Document.user_id == user.id
    count = select(func.count()).select_from(Document)
    analysed = db.execute(
        select(Subject.id, Subject.name, func.max(AnalysisRun.created_at))
        .join(AnalysisRun, AnalysisRun.subject_id == Subject.id)
        .where(Subject.user_id == user.id, AnalysisRun.status == ExtractionStatus.done)
        .group_by(Subject.id, Subject.name)
        .order_by(func.max(AnalysisRun.created_at).desc())
        .limit(5)
    ).all()
    return DashboardOut(
        recent_analyses=[
            {"subject_id": i, "name": name, "analysed_at": at} for i, name, at in analysed
        ],
        progress_percent=preparation_progress(db, user.id),
        total_documents=db.scalar(count.where(mine)),
        question_papers=db.scalar(
            count.where(
                mine,
                Document.doc_type == DocType.question_paper,
                Document.extraction_status == ExtractionStatus.done,
            )
        ),
        subjects=db.scalar(
            select(func.count()).select_from(Subject).where(Subject.user_id == user.id)
        ),
        recent_documents=db.scalars(
            select(Document).where(mine).order_by(Document.created_at.desc()).limit(5)
        ).all(),
    )
