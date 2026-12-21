"""Database side of mock tests, shared by the API and the agent."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analysis.service import load_records
from ..models import MockTest, MockTestQuestion, StudentAnswer, Subject
from ..planning.service import latest_analysis, topic_list
from .blueprint import historical_sections
from .service import topic_performance


def topics_for_test(db: Session, user_id: str, subject: Subject, topic_ids: list[str]):
    """Syllabus topics with priority and past questions, optionally limited to some."""
    rows, warnings = topic_list(db, user_id, subject)
    result = latest_analysis(db, user_id, subject.id)
    evidence = {t["topic_id"]: t["evidence"] for t in result["topics"]} if result else {}
    wanted = set(topic_ids)
    topics = [
        {**r, "evidence": evidence.get(r["topic_id"], [])}
        for r in rows
        if not wanted or r["topic_id"] in wanted
    ]
    return topics, warnings


def format_for(db: Session, user_id: str, subject_id: str, total_marks: float):
    return historical_sections(load_records(db, user_id, subject_id), total_marks)


def questions_of(db: Session, test: MockTest) -> list[MockTestQuestion]:
    return db.scalars(
        select(MockTestQuestion)
        .where(MockTestQuestion.test_id == test.id)
        .order_by(MockTestQuestion.position)
    ).all()


def answers_of(db: Session, questions: list[MockTestQuestion]) -> dict[str, StudentAnswer]:
    found = db.scalars(
        select(StudentAnswer).where(StudentAnswer.question_id.in_([q.id for q in questions]))
    )
    return {a.question_id: a for a in found}


def performance(db: Session, test: MockTest) -> tuple[float, list[dict]]:
    """(score, per-topic results) of a marked test."""
    questions = questions_of(db, test)
    answers = answers_of(db, questions)
    rows = [(q.topic_name, answers[q.id].marks_awarded or 0.0, q.marks) for q in questions]
    return sum(r[1] for r in rows), topic_performance(rows)
