"""Chunk a processed document, embed the chunks and store them."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import (
    DocType,
    Document,
    DocumentChunk,
    DocumentPage,
    ExtractedQuestion,
    SyllabusCourse,
    SyllabusTopic,
    SyllabusUnit,
    new_id,
)
from .chunking import Chunk, page_chunks, question_chunks, syllabus_chunks
from .embeddings import get_embedder
from .store import get_store


def _build(db: Session, document: Document) -> list[Chunk]:
    pages = {
        p.page_number: p.text
        for p in db.scalars(select(DocumentPage).where(DocumentPage.document_id == document.id))
    }
    chunks: list[Chunk] = []
    complete = False
    if document.doc_type == DocType.question_paper:
        rows = db.scalars(
            select(ExtractedQuestion)
            .where(ExtractedQuestion.document_id == document.id)
            .order_by(ExtractedQuestion.position)
        ).all()
        chunks = question_chunks(rows)
        complete = bool(chunks) and all(q.verified for q in rows)
    elif document.doc_type == DocType.syllabus:
        courses = db.scalars(
            select(SyllabusCourse).where(SyllabusCourse.document_id == document.id)
        ).all()
        units = db.scalars(
            select(SyllabusUnit)
            .where(SyllabusUnit.course_id.in_([c.id for c in courses]))
            .order_by(SyllabusUnit.position)
        ).all()
        topics = db.scalars(
            select(SyllabusTopic)
            .where(SyllabusTopic.unit_id.in_([u.id for u in units]))
            .order_by(SyllabusTopic.position)
        ).all()
        chunks = syllabus_chunks(courses, units, topics)
        complete = bool(chunks) and all(t.verified for t in topics)
    # Without trustworthy structure, also index the raw page text so nothing is lost.
    return chunks if complete else chunks + page_chunks(pages)


def index_document(db: Session, document_id: str) -> None:
    document = db.get(Document, document_id)
    chunks = _build(db, document)
    user_id = document.user_id
    db.commit()  # embedding is slow; hold no transaction meanwhile

    embedder = get_embedder()
    texts = [c.text for c in chunks]
    dense = embedder.dense(texts) if texts else []
    sparse = embedder.sparse(texts) if texts else []

    document = db.get(Document, document_id, populate_existing=True)
    if document is None:
        return
    ids = [new_id() for _ in chunks]
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    db.add_all(
        DocumentChunk(
            id=chunk_id,
            document_id=document_id,
            user_id=user_id,
            position=position,
            page=c.page,
            kind=c.kind,
            unit=c.unit,
            question_id=c.question_id,
            text=c.text,
        )
        for position, (chunk_id, c) in enumerate(zip(ids, chunks, strict=True))
    )
    payloads = [
        {
            "user_id": user_id,
            "document_id": document_id,
            "page": c.page,
            "kind": c.kind,
            "unit": c.unit,
            "doc_type": document.doc_type.value,
        }
        for c in chunks
    ]
    get_store().replace_document(embedder.name, document_id, ids, dense, sparse, payloads)
    document.index_model = embedder.name
