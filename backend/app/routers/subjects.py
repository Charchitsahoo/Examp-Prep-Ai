from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Subject, User
from ..schemas import SubjectIn, SubjectOut
from ..security import current_user

router = APIRouter(prefix="/subjects", tags=["subjects"])


def owned_subject(db: Session, user: User, subject_id: str) -> Subject:
    subject = db.get(Subject, subject_id)
    if subject is None or subject.user_id != user.id:
        raise HTTPException(404, "Subject not found")
    return subject


@router.get("", response_model=list[SubjectOut])
def list_subjects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Subject).where(Subject.user_id == user.id).order_by(Subject.name)
    return db.scalars(query).all()


@router.post("", response_model=SubjectOut, status_code=201)
def create_subject(
    body: SubjectIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    subject = Subject(user_id=user.id, name=body.name, code=body.code or None)
    db.add(subject)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "You already have a subject with this name") from exc
    return subject


@router.delete("/{subject_id}", status_code=204)
def delete_subject(
    subject_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Documents in the subject are kept and become unassigned."""
    db.delete(owned_subject(db, user, subject_id))
    db.commit()
