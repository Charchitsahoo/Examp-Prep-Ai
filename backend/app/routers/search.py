from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import DocType, ExtractedQuestion, User
from ..rag.retriever import retrieve, similar_questions
from ..ratelimit import ASK
from ..security import current_user
from .documents import owned_document
from .subjects import owned_subject

router = APIRouter(tags=["search"])


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    subject_id: str | None = None
    document_id: str | None = None
    doc_type: DocType | None = None
    limit: int = Field(6, ge=1, le=20)
    rewrite: bool = False


class HitOut(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    doc_type: DocType
    year: int | None
    page: int | None
    kind: str
    unit: str | None
    question_id: str | None
    text: str
    score: float
    similarity: float


@router.post("/search", response_model=list[HitOut], dependencies=[ASK])
def search(body: SearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.subject_id:
        owned_subject(db, user, body.subject_id)
    if body.document_id:
        owned_document(db, user, body.document_id)
    return [asdict(hit) for hit in retrieve(db, user.id, **body.model_dump())]


@router.get("/questions/{question_id}/similar", response_model=list[HitOut])
def similar(question_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    question = db.get(ExtractedQuestion, question_id)
    if question is None or question.user_id != user.id:
        raise HTTPException(404, "Question not found")
    return [asdict(hit) for hit in similar_questions(db, user.id, question_id)]
