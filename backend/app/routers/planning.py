from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import StudentProgress, StudyPlan, Subject, User
from ..planning.questions import MAX_TOPICS, QuestionKind, important_questions, pick_topics
from ..planning.scheduler import MAX_DAYS
from ..planning.service import latest_analysis, schedule, topic_list
from ..ratelimit import GENERATE
from ..security import current_user
from .subjects import owned_subject

router = APIRouter(tags=["planning"])


class PlanIn(BaseModel):
    subject_id: str
    exam_date: date
    daily_hours: float = Field(ge=0.5, le=16)


class ProgressIn(BaseModel):
    topic_id: str
    done: bool | None = None
    difficulty: int | None = Field(None, ge=1, le=3)


class PlanOut(BaseModel):
    id: str | None = None
    exam_date: date | None = None
    daily_hours: float | None = None
    topics: list[dict] = []
    days: list[dict] = []
    not_scheduled: list[str] = []
    warnings: list[str] = []


class QuestionsIn(BaseModel):
    topic_ids: list[str] = Field(default=[], max_length=MAX_TOPICS)
    types: list[QuestionKind] = Field(min_length=1)
    count: int = Field(5, ge=1, le=10)


def _view(db: Session, user: User, subject: Subject) -> PlanOut:
    """The schedule is worked out on every read, from today and the latest progress."""
    plan = db.scalar(
        select(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.subject_id == subject.id)
    )
    topics, warnings = topic_list(db, user.id, subject)
    out = PlanOut(topics=topics, warnings=warnings)
    if not plan:
        return out
    out.id, out.exam_date, out.daily_hours = plan.id, plan.exam_date, plan.daily_hours
    today = date.today()
    if plan.exam_date <= today:
        out.warnings.append("The exam date has passed. Set a new one.")
    elif topics:
        built = schedule(topics, plan.exam_date, plan.daily_hours, today)
        out.days, out.not_scheduled = built["days"], built["not_scheduled"]
    return out


@router.get("/study-plans", response_model=PlanOut)
def get_plan(subject_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _view(db, user, owned_subject(db, user, subject_id))


@router.post("/study-plans/generate", response_model=PlanOut)
def generate(body: PlanIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    subject = owned_subject(db, user, body.subject_id)
    ahead = (body.exam_date - date.today()).days
    if not 1 <= ahead <= MAX_DAYS:
        raise HTTPException(422, f"Choose an exam date 1 to {MAX_DAYS} days from today.")
    if not topic_list(db, user.id, subject)[0]:
        raise HTTPException(409, "Upload a syllabus for this subject first.")
    plan = db.scalar(
        select(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.subject_id == subject.id)
    )
    if not plan:
        plan = StudyPlan(user_id=user.id, subject_id=subject.id)
        db.add(plan)
    plan.exam_date, plan.daily_hours = body.exam_date, body.daily_hours
    db.commit()
    return _view(db, user, subject)


@router.patch("/study-plans/{plan_id}/progress", response_model=PlanOut)
def update_progress(
    plan_id: str,
    body: ProgressIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    plan = db.get(StudyPlan, plan_id)
    if not plan or plan.user_id != user.id:
        raise HTTPException(404, "Study plan not found")
    subject = owned_subject(db, user, plan.subject_id)
    if body.topic_id not in {t["topic_id"] for t in topic_list(db, user.id, subject)[0]}:
        raise HTTPException(404, "Topic not found")
    row = db.scalar(
        select(StudentProgress).where(
            StudentProgress.user_id == user.id, StudentProgress.topic_id == body.topic_id
        )
    )
    if not row:
        row = StudentProgress(user_id=user.id, topic_id=body.topic_id, done=False, difficulty=2)
        db.add(row)
    if body.done is not None:
        row.done = body.done
    if body.difficulty is not None:
        row.difficulty = body.difficulty
    db.commit()
    return _view(db, user, subject)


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
