"""Join a subject's topics, analysis and progress into a study plan."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analysis.service import load_topics
from ..models import AnalysisRun, ExtractionStatus, StudentProgress, StudyPlan, Subject
from .scheduler import Topic, build_schedule


def latest_analysis(db: Session, user_id: str, subject_id: str) -> dict | None:
    run = db.scalar(
        select(AnalysisRun)
        .where(
            AnalysisRun.user_id == user_id,
            AnalysisRun.subject_id == subject_id,
            AnalysisRun.status == ExtractionStatus.done,
        )
        .order_by(AnalysisRun.created_at.desc())
        .limit(1)
    )
    return run.result if run else None


def topic_list(db: Session, user_id: str, subject: Subject) -> tuple[list[dict], list[str]]:
    """Syllabus topics with their priority and the student's progress, plus warnings."""
    topics, units = load_topics(db, user_id, subject)
    result = latest_analysis(db, user_id, subject.id)
    ranked = {t["topic_id"]: t for t in result["topics"]} if result else {}
    progress = {
        p.topic_id: p
        for p in db.scalars(
            select(StudentProgress).where(
                StudentProgress.user_id == user_id,
                StudentProgress.topic_id.in_([t.id for t in topics]),
            )
        )
    }
    rows = []
    for topic in topics:
        unit = units[topic.unit_id]
        found, mine = ranked.get(topic.id), progress.get(topic.id)
        rows.append(
            {
                "topic_id": topic.id,
                "name": topic.name,
                "unit": f"Unit {unit.number}: {unit.title}" if unit.number else unit.title,
                "score": found["score"] if found else 0.0,
                "priority": found["priority"] if found else "Not analysed",
                "done": mine.done if mine else False,
                "difficulty": mine.difficulty if mine else 2,
            }
        )
    rows.sort(key=lambda r: (-r["score"], r["unit"], r["name"]))

    warnings = []
    if not topics:
        warnings.append("Upload a syllabus for this subject to get topics to plan.")
    elif not result:
        warnings.append(
            "This subject has not been analysed, so all topics are treated as equally important."
        )
    elif any(t["topic_id"] not in ranked for t in rows):
        warnings.append("The syllabus changed since the last analysis. Run the analysis again.")
    return rows, warnings


def schedule(rows: list[dict], exam: date, daily_hours: float, today: date) -> dict:
    topics = [Topic(r["topic_id"], r["name"], r["score"], r["difficulty"], r["done"]) for r in rows]
    return build_schedule(topics, today, exam, daily_hours)


def preparation_progress(db: Session, user_id: str) -> int | None:
    """Percentage of topics marked done in subjects that have a study plan."""
    total = done = 0
    for plan in db.scalars(select(StudyPlan).where(StudyPlan.user_id == user_id)):
        rows, _ = topic_list(db, user_id, db.get(Subject, plan.subject_id))
        total += len(rows)
        done += sum(r["done"] for r in rows)
    return round(100 * done / total) if total else None
