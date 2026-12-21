"""Read access to extracted syllabi and questions."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    Document,
    ExtractedQuestion,
    SyllabusCourse,
    SyllabusTopic,
    SyllabusUnit,
    User,
)
from ..schemas import CourseRecord, QuestionRecord, TopicRecord, UnitRecord
from ..security import current_user
from .documents import owned_document
from .subjects import owned_subject

router = APIRouter(tags=["extracted data"])


def _questions(db: Session, user: User, *where) -> list[QuestionRecord]:
    query = (
        select(ExtractedQuestion, Document.year, Document.filename)
        .join(Document, Document.id == ExtractedQuestion.document_id)
        .where(ExtractedQuestion.user_id == user.id, *where)
        .order_by(Document.year, Document.filename, Document.id, ExtractedQuestion.position)
    )
    return [
        QuestionRecord.model_validate(q).model_copy(update={"year": year, "filename": filename})
        for q, year, filename in db.execute(query)
    ]


def _courses(db: Session, user: User, *where) -> list[CourseRecord]:
    query = (
        select(SyllabusCourse, Document.filename)
        .join(Document, Document.id == SyllabusCourse.document_id)
        .where(SyllabusCourse.user_id == user.id, *where)
        .order_by(SyllabusCourse.name)
    )
    courses = []
    for course, filename in db.execute(query).all():
        units = db.scalars(
            select(SyllabusUnit)
            .where(SyllabusUnit.course_id == course.id)
            .order_by(SyllabusUnit.position)
        ).all()
        topics = db.scalars(
            select(SyllabusTopic)
            .where(SyllabusTopic.unit_id.in_([u.id for u in units]))
            .order_by(SyllabusTopic.position)
        ).all()
        courses.append(
            CourseRecord(
                id=course.id,
                document_id=course.document_id,
                filename=filename,
                name=course.name,
                code=course.code,
                objectives=course.objectives,
                units=[
                    UnitRecord(
                        id=u.id,
                        number=u.number,
                        title=u.title,
                        marks=u.marks,
                        topics=[TopicRecord.model_validate(t) for t in topics if t.unit_id == u.id],
                    )
                    for u in units
                ],
            )
        )
    return courses


@router.get("/documents/{document_id}/questions", response_model=list[QuestionRecord])
def document_questions(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    owned_document(db, user, document_id)
    return _questions(db, user, ExtractedQuestion.document_id == document_id)


@router.get("/documents/{document_id}/syllabus", response_model=list[CourseRecord])
def document_syllabus(
    document_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    owned_document(db, user, document_id)
    return _courses(db, user, SyllabusCourse.document_id == document_id)


@router.get("/subjects/{subject_id}/questions", response_model=list[QuestionRecord])
def subject_questions(
    subject_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    owned_subject(db, user, subject_id)
    return _questions(db, user, Document.subject_id == subject_id)


@router.get("/subjects/{subject_id}/topics", response_model=list[CourseRecord])
def subject_topics(
    subject_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    owned_subject(db, user, subject_id)
    return _courses(db, user, Document.subject_id == subject_id)
