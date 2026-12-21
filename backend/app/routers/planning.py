from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..analysis.service import latest_analysis
from ..db import get_db
from ..models import User
from ..planning.questions import MAX_TOPICS, QuestionKind, important_questions, pick_topics
from ..ratelimit import GENERATE
from ..security import current_user
from .subjects import owned_subject

router = APIRouter(tags=["important questions"])


class QuestionsIn(BaseModel):
    topic_ids: list[str] = Field(default=[], max_length=MAX_TOPICS)
    types: list[QuestionKind] = Field(min_length=1)
    count: int = Field(5, ge=1, le=10)


@router.post("/subjects/{subject_id}/important-questions", dependencies=[GENERATE])
def questions(
    subject_id: str,
    body: QuestionsIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    subject = owned_subject(db, user, subject_id)
    result = latest_analysis(db, user.id, subject.id)
    if not result:
        raise HTTPException(409, "Run the analysis for this subject first.")
    topics = pick_topics(result, body.topic_ids)
    if not topics:
        raise HTTPException(404, "Topic not found")
    db.commit()  # the model call is slow
    return important_questions(topics, list(dict.fromkeys(body.types)), body.count)
