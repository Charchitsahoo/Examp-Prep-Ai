from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..agent.graph import run_agent
from ..agent.state import Context
from ..db import get_db
from ..models import ChatMessage, User, utcnow
from ..ratelimit import ASK
from ..security import current_user
from .subjects import owned_subject

router = APIRouter(prefix="/chat", tags=["chat"])
HISTORY_TURNS = 6


class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    subject_id: str | None = None


class Citation(BaseModel):
    number: int
    document_id: str
    filename: str
    page: int | None
    year: int | None
    snippet: str


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    citations: list[Citation]
    tools: list[str]
    created_at: datetime


def _conversation(user: User, subject_id: str | None):
    return select(ChatMessage).where(
        ChatMessage.user_id == user.id,
        ChatMessage.subject_id.is_(None)
        if subject_id is None
        else ChatMessage.subject_id == subject_id,
    )


def _check(db: Session, user: User, subject_id: str | None) -> None:
    if subject_id:
        owned_subject(db, user, subject_id)


@router.get("", response_model=list[MessageOut])
def history(
    subject_id: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _check(db, user, subject_id)
    query = _conversation(user, subject_id).order_by(ChatMessage.created_at)
    return db.scalars(query).all()


@router.delete("", status_code=204)
def clear(
    subject_id: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _check(db, user, subject_id)
    ids = _conversation(user, subject_id).with_only_columns(ChatMessage.id)
    db.execute(delete(ChatMessage).where(ChatMessage.id.in_(ids)))
    db.commit()


@router.post("", response_model=MessageOut, dependencies=[ASK])
def chat(body: ChatIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check(db, user, body.subject_id)
    previous = db.scalars(
        _conversation(user, body.subject_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(HISTORY_TURNS)
    ).all()
    history = [(m.role, m.content) for m in reversed(previous)]
    db.commit()  # the agent makes slow model calls

    context = Context(db=db, user_id=user.id, subject_id=body.subject_id)
    state = run_agent(context, body.message, history)

    asked_at = utcnow()
    citations = [
        {
            "number": number,
            "document_id": s.document_id,
            "filename": s.filename,
            "page": s.page,
            "year": s.year,
            "snippet": s.text[:300],
        }
        for number, s in enumerate(state.get("citations", []), 1)
    ]
    owner = {"user_id": user.id, "subject_id": body.subject_id}
    db.add(
        ChatMessage(
            role="user", content=body.message, citations=[], tools=[], created_at=asked_at, **owner
        )
    )
    reply = ChatMessage(
        role="assistant",
        content=state["answer"],
        citations=citations,
        tools=state.get("used", []),
        created_at=asked_at + timedelta(microseconds=1),
        **owner,
    )
    db.add(reply)
    db.commit()
    return reply
