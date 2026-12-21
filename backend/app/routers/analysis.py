from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analysis.service import fingerprint, load_records, load_topics
from ..db import get_db
from ..models import AnalysisRun, ExtractionStatus, User
from ..ratelimit import GENERATE
from ..security import current_user
from .subjects import owned_subject

router = APIRouter(tags=["analysis"])
PENDING = (ExtractionStatus.queued, ExtractionStatus.running)


class AnalysisOut(BaseModel):
    status: ExtractionStatus  # of the latest run
    error: str | None = None
    # The latest successful result, kept while a newer run is pending or failed.
    result: dict | None = None
    analysed_at: datetime | None = None
    stale: bool = False


def _runs(db: Session, user_id: str, subject_id: str):
    return (
        select(AnalysisRun)
        .where(AnalysisRun.user_id == user_id, AnalysisRun.subject_id == subject_id)
        .order_by(AnalysisRun.created_at.desc())
    )


def _view(db: Session, user: User, subject) -> AnalysisOut:
    query = _runs(db, user.id, subject.id)
    latest = db.scalar(query.limit(1))
    if latest is None:
        return AnalysisOut(status=ExtractionStatus.none)
    done = db.scalar(query.where(AnalysisRun.status == ExtractionStatus.done).limit(1))
    out = AnalysisOut(status=latest.status, error=latest.error)
    if done:
        topics, _ = load_topics(db, user.id, subject)
        records = load_records(db, user.id, subject.id)
        out.result = done.result
        out.analysed_at = done.created_at
        out.stale = fingerprint(records, topics) != done.fingerprint
    return out


@router.get("/subjects/{subject_id}/analysis", response_model=AnalysisOut)
def get_analysis(
    subject_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return _view(db, user, owned_subject(db, user, subject_id))


@router.post(
    "/subjects/{subject_id}/analysis",
    response_model=AnalysisOut,
    status_code=202,
    dependencies=[GENERATE],
)
def start_analysis(
    subject_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Queue an analysis. Does nothing if one is already pending."""
    subject = owned_subject(db, user, subject_id)
    latest = db.scalar(_runs(db, user.id, subject.id).limit(1))
    if latest is None or latest.status not in PENDING:
        db.add(AnalysisRun(user_id=user.id, subject_id=subject.id))
        db.commit()
    return _view(db, user, subject)
