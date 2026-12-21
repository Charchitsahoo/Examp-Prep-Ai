from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .. import llm
from ..db import get_db
from ..mock import tests
from ..mock.blueprint import MAX_QUESTIONS, Section
from ..mock.service import MockError, mark, write_paper
from ..models import MockStatus, MockTest, MockTestQuestion, StudentAnswer, User, utcnow
from ..ratelimit import GENERATE
from ..security import current_user
from .subjects import owned_subject

router = APIRouter(prefix="/mock-tests", tags=["mock tests"])
GRACE = timedelta(seconds=60)


class SectionIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    count: int = Field(ge=1, le=MAX_QUESTIONS)
    marks: float = Field(gt=0, le=50)


class TestIn(BaseModel):
    subject_id: str
    total_marks: float = Field(50, ge=5, le=200)
    duration_minutes: int = Field(60, ge=5, le=240)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    # Empty: copy the format of the latest past paper.
    sections: list[SectionIn] = Field(default=[], max_length=6)
    topic_ids: list[str] = Field(default=[], max_length=50)


class AnswerIn(BaseModel):
    question_id: str
    text: str = Field(max_length=10_000)


class SubmitIn(BaseModel):
    answers: list[AnswerIn] = Field(default=[], max_length=MAX_QUESTIONS)


class TestSummary(BaseModel):
    id: str
    subject_id: str
    title: str
    total_marks: float
    duration_minutes: int
    difficulty: str
    status: MockStatus
    score: float | None
    created_at: datetime


class QuestionOut(BaseModel):
    id: str
    section: str
    marks: float
    text: str
    origin: str


class TestOut(TestSummary):
    format_source: str
    warnings: list[str]
    seconds_left: int | None
    questions: list[QuestionOut]


class QuestionResult(QuestionOut):
    topic: str
    answer: str
    marks_awarded: float | None
    feedback: str | None
    key_points: list[str]
    missing_points: list[str]
    source: dict | None


class ResultsOut(TestSummary):
    late: bool
    topics: list[dict]
    questions: list[QuestionResult]


def _owned(db: Session, user: User, test_id: str) -> MockTest:
    test = db.get(MockTest, test_id)
    if not test or test.user_id != user.id:
        raise HTTPException(404, "Mock test not found")
    return test


def _summary(test: MockTest) -> dict:
    return {name: getattr(test, name) for name in TestSummary.model_fields}


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _deadline(test: MockTest) -> datetime:
    return _aware(test.started_at) + timedelta(minutes=test.duration_minutes)


def _view(db: Session, test: MockTest) -> TestOut:
    """The paper as the student may see it: no marking points, and hidden until started."""
    seconds = None
    questions = []
    if test.status != MockStatus.ready:
        questions = [
            QuestionOut.model_validate(q, from_attributes=True)
            for q in tests.questions_of(db, test)
        ]
    if test.status == MockStatus.in_progress:
        seconds = max(0, int((_deadline(test) - utcnow()).total_seconds()))
    return TestOut(
        **_summary(test),
        format_source=test.format_source,
        warnings=test.warnings,
        seconds_left=seconds,
        questions=questions,
    )


@router.get("", response_model=list[TestSummary])
def list_tests(
    subject_id: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    query = select(MockTest).where(MockTest.user_id == user.id)
    if subject_id:
        query = query.where(MockTest.subject_id == subject_id)
    return [_summary(t) for t in db.scalars(query.order_by(MockTest.created_at.desc()))]


@router.post("/generate", response_model=TestOut, status_code=201, dependencies=[GENERATE])
def generate(body: TestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    subject = owned_subject(db, user, body.subject_id)
    topics, warnings = tests.topics_for_test(db, user.id, subject, body.topic_ids)
    if body.sections:
        sections = [Section(s.title, s.count, s.marks) for s in body.sections]
        source = "your sections"
    else:
        sections, source = tests.format_for(db, user.id, subject.id, body.total_marks)
    if sum(s.count for s in sections) > MAX_QUESTIONS:
        raise HTTPException(422, f"A test can have at most {MAX_QUESTIONS} questions.")
    name = subject.name
    db.commit()  # the model call is slow
    try:
        questions, problems = write_paper(sections, topics, body.difficulty)
    except MockError as exc:
        raise HTTPException(409 if not topics else 503, str(exc)) from exc

    test = MockTest(
        user_id=user.id,
        subject_id=body.subject_id,
        title=f"{name} mock test",
        total_marks=sum(q["marks"] for q in questions),
        duration_minutes=body.duration_minutes,
        difficulty=body.difficulty,
        format_source=source,
        warnings=warnings + problems,
    )
    db.add(test)
    db.flush()
    db.add_all(
        MockTestQuestion(user_id=user.id, test_id=test.id, position=i, **q)
        for i, q in enumerate(questions)
    )
    db.commit()
    return _view(db, test)


@router.get("/{test_id}", response_model=TestOut)
def get_test(test_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _view(db, _owned(db, user, test_id))


@router.post("/{test_id}/start", response_model=TestOut)
def start(test_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    test = _owned(db, user, test_id)
    if test.status == MockStatus.ready:
        test.status, test.started_at = MockStatus.in_progress, utcnow()
        db.commit()
    return _view(db, test)


@router.delete("/{test_id}", status_code=204)
def remove(test_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    test = _owned(db, user, test_id)
    db.execute(delete(MockTest).where(MockTest.id == test.id))
    db.commit()


@router.post("/{test_id}/submit", response_model=ResultsOut, dependencies=[GENERATE])
def submit(
    test_id: str,
    body: SubmitIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Save the answers, then mark them. If marking fails, submitting again retries it."""
    test = _owned(db, user, test_id)
    if test.status == MockStatus.ready:
        raise HTTPException(409, "Start the test first.")
    if test.status == MockStatus.evaluated:
        raise HTTPException(409, "This test has already been marked.")
    if test.status == MockStatus.in_progress:
        questions = tests.questions_of(db, test)
        given = {a.question_id: a.text for a in body.answers}
        now = utcnow()
        # Claim the test so that two submissions cannot both save answers.
        claimed = db.execute(
            update(MockTest)
            .where(MockTest.id == test.id, MockTest.status == MockStatus.in_progress)
            .values(
                status=MockStatus.submitted,
                submitted_at=now,
                late=now > _deadline(test) + GRACE,
            )
        ).rowcount
        if not claimed:
            raise HTTPException(409, "This test has already been submitted.")
        db.add_all(
            StudentAnswer(user_id=user.id, question_id=q.id, text=given.get(q.id, ""))
            for q in questions
        )
        db.commit()
        db.refresh(test)

    questions = tests.questions_of(db, test)
    answers = tests.answers_of(db, questions)
    items = [
        {"text": q.text, "marks": q.marks, "key_points": q.key_points, "answer": answers[q.id].text}
        for q in questions
    ]
    db.commit()  # the model call is slow
    try:
        marked = mark(items)
    except llm.LLMError as exc:
        raise HTTPException(503, f"Your answers are saved but not yet marked. {exc}") from exc
    answers = tests.answers_of(db, tests.questions_of(db, test))
    for question, result in zip(questions, marked, strict=True):
        answer = answers[question.id]
        answer.marks_awarded = result["marks_awarded"]
        answer.feedback = result["feedback"]
        answer.missing_points = result["missing_points"]
    test.status = MockStatus.evaluated
    test.score = sum(r["marks_awarded"] for r in marked)
    db.commit()
    return _results(db, test)


def _results(db: Session, test: MockTest) -> ResultsOut:
    questions = tests.questions_of(db, test)
    answers = tests.answers_of(db, questions)
    marked = test.status == MockStatus.evaluated
    return ResultsOut(
        **_summary(test),
        late=test.late,
        topics=tests.performance(db, test)[1] if marked else [],
        questions=[
            QuestionResult(
                id=q.id,
                section=q.section,
                marks=q.marks,
                text=q.text,
                origin=q.origin,
                topic=q.topic_name,
                answer=answers[q.id].text,
                marks_awarded=answers[q.id].marks_awarded,
                feedback=answers[q.id].feedback,
                key_points=q.key_points if marked else [],
                missing_points=answers[q.id].missing_points or [],
                source=q.source,
            )
            for q in questions
        ],
    )


@router.get("/{test_id}/results", response_model=ResultsOut)
def results(test_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    test = _owned(db, user, test_id)
    if test.status not in (MockStatus.submitted, MockStatus.evaluated):
        raise HTTPException(409, "Submit the test to see results.")
    return _results(db, test)
