"""Run the analysis for one subject and store the result."""

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    AnalysisRun,
    DocType,
    Document,
    ExtractedQuestion,
    ExtractionStatus,
    QuestionTopicMapping,
    Subject,
    SyllabusCourse,
    SyllabusTopic,
    SyllabusUnit,
    TopicStatistic,
)
from ..rag.embeddings import get_embedder
from .mapping import map_questions
from .stats import (
    Record,
    Weights,
    cluster,
    explain,
    marks_by_unit_and_year,
    score_groups,
    summarise,
)

FEW_PAPERS = 3


class AnalysisError(Exception):
    """A reason the analysis cannot run, safe to show the user."""


def load_records(db: Session, user_id: str, subject_id: str) -> list[Record]:
    rows = db.execute(
        select(ExtractedQuestion, Document)
        .join(Document, Document.id == ExtractedQuestion.document_id)
        .where(
            ExtractedQuestion.user_id == user_id,
            Document.subject_id == subject_id,
            Document.doc_type == DocType.question_paper,
        )
        .order_by(Document.year, Document.id, ExtractedQuestion.position)
    ).all()
    children: dict[str, list] = {}
    for question, _ in rows:
        if question.parent_id:
            children.setdefault(question.parent_id, []).append(question)

    records = []
    for question, document in rows:
        if question.parent_id or not question.verified:
            continue
        parts = [p for p in children.get(question.id, []) if p.verified]
        # Count marked sub-questions separately; otherwise the question is one item.
        if any(p.marks is not None for p in parts):
            items = [(p, f"{question.text}\n{p.text}".strip()) for p in parts]
        else:
            text = "\n".join(filter(None, [question.text, *(p.text for p in parts)]))
            items = [(question, text)] if text else []
        records += [
            Record(
                item.id,
                document.id,
                document.filename,
                document.year,
                item.page,
                item.number,
                text,
                item.marks,
                item.question_type,
            )  # fmt: skip
            for item, text in items
        ]
    return records


def load_topics(db: Session, user_id: str, subject: Subject):
    """(topics, units by id). Repeated syllabus uploads do not duplicate topics."""
    courses = db.scalars(
        select(SyllabusCourse)
        .join(Document, Document.id == SyllabusCourse.document_id)
        .where(
            SyllabusCourse.user_id == user_id,
            Document.subject_id == subject.id,
            Document.doc_type == DocType.syllabus,
        )
        .order_by(Document.created_at.desc())
    ).all()
    # A university syllabus may hold many courses; prefer the one named like the subject.
    wanted = {v.strip().lower() for v in (subject.name, subject.code) if v}
    matching = [c for c in courses if {c.name.lower(), (c.code or "").lower()} & wanted]
    courses = matching or courses

    units = {
        u.id: u
        for u in db.scalars(
            select(SyllabusUnit)
            .where(SyllabusUnit.course_id.in_([c.id for c in courses]))
            .order_by(SyllabusUnit.position)
        )
    }
    topics, seen = [], set()
    for topic in db.scalars(
        select(SyllabusTopic)
        .where(SyllabusTopic.unit_id.in_(list(units)))
        .order_by(SyllabusTopic.position)
    ):
        key = " ".join(topic.name.lower().split())
        if key not in seen:
            seen.add(key)
            topics.append(topic)
    return topics, units


def fingerprint(records: list[Record], topics: list) -> str:
    """Changes when the papers, their years or the syllabus change."""
    parts = sorted(f"{r.id}:{r.year}:{r.marks}" for r in records) + sorted(t.id for t in topics)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _label(unit) -> str:
    return f"Unit {unit.number}: {unit.title}" if unit.number else unit.title


def _evidence(record: Record) -> dict:
    return {
        "question_id": record.id,
        "document_id": record.document_id,
        "filename": record.filename,
        "year": record.year,
        "page": record.page,
        "number": record.number,
        "text": record.text,
        "marks": record.marks,
    }


def run_analysis(db: Session, run_id: str) -> None:
    run = db.get(AnalysisRun, run_id)
    user_id = run.user_id
    subject = db.get(Subject, run.subject_id)
    records = load_records(db, user_id, subject.id)
    topics, units = load_topics(db, user_id, subject)
    if not records:
        raise AnalysisError(
            "No analysed question papers in this subject. Upload papers, assign them to the "
            "subject and wait for analysis to finish."
        )
    if not topics:
        raise AnalysisError("No analysed syllabus in this subject. Upload one and assign it.")
    stamp = fingerprint(records, topics)
    names = [
        f"{_label(units[t.unit_id])} - {t.name}"
        + (f" ({', '.join(t.subtopics)})" if t.subtopics else "")
        for t in topics
    ]
    db.commit()  # model calls are slow; hold no transaction

    settings = get_settings()
    embedder = get_embedder()
    texts = [r.text for r in records]
    assigned, method, warning = map_questions(embedder, texts, names)
    groups = cluster(embedder.dense(texts), texts, settings.similar_question_threshold)
    result = build_result(records, topics, units, assigned, groups, settings.priority_weights)
    result["method"] = method
    result["warnings"] = [w for w in [warning, *result["warnings"]] if w]

    run = db.get(AnalysisRun, run_id, populate_existing=True)
    if run is None:
        return  # subject deleted meanwhile
    _store(db, run, records, topics, assigned, result)
    run.result = result
    run.fingerprint = stamp


def build_result(records, topics, units, assigned, groups, weights: Weights) -> dict:
    papers = len({r.document_id for r in records})
    latest = max((r.year for r in records if r.year), default=None)

    by_topic: list[list[tuple[Record, float]]] = [[] for _ in topics]
    by_unit: dict[str, dict[str, tuple[Record, float]]] = {u: {} for u in units}
    mapped: list[tuple[Record, str, float]] = []
    for record, indices in zip(records, assigned, strict=True):
        for index in indices:
            share = 1 / len(indices)
            unit_id = topics[index].unit_id
            by_topic[index].append((record, share))
            mapped.append((record, unit_id, share))
            # A question on two topics of one unit counts once for the unit.
            previous = by_unit[unit_id].get(record.id, (record, 0.0))[1]
            by_unit[unit_id][record.id] = (record, previous + share)

    variation_of = {i: n for n, group in enumerate(groups) for i in group}
    index_of = {r.id: i for i, r in enumerate(records)}

    topic_stats = {t.id: summarise(by_topic[i]) for i, t in enumerate(topics)}
    score_groups(topic_stats, papers, latest, weights)
    topic_rows = [
        {
            "topic_id": t.id,
            "name": t.name,
            "subtopics": t.subtopics,
            "unit_id": t.unit_id,
            "unit": _label(units[t.unit_id]),
            "variations": len({variation_of[index_of[r.id]] for r, _ in by_topic[i]}),
            "explanation": explain(topic_stats[t.id], papers),
            "evidence": [_evidence(r) for r, _ in by_topic[i]],
            **topic_stats[t.id],
        }
        for i, t in enumerate(topics)
    ]

    unit_stats = {u: summarise(list(found.values())) for u, found in by_unit.items()}
    score_groups(unit_stats, papers, latest, weights)
    all_marks = sum(s["total_marks"] for s in unit_stats.values())
    trend = marks_by_unit_and_year(mapped)
    unit_rows = [
        {
            "unit_id": u,
            "name": _label(unit),
            "marks_share": round(100 * unit_stats[u]["total_marks"] / all_marks, 1)
            if all_marks
            else 0.0,
            "marks_by_year": trend.get(u, {}),
            **unit_stats[u],
        }
        for u, unit in units.items()
    ]

    repeated = [
        {
            "text": records[group[0]].text,
            "papers": len({records[i].document_id for i in group}),
            "occurrences": [_evidence(records[i]) for i in group],
        }
        for group in groups
        if len({records[i].document_id for i in group}) > 1
    ]

    warnings = []
    if papers < FEW_PAPERS:
        warnings.append(f"Only {papers} paper(s) analysed: rankings are weak evidence.")
    if any(r.year is None for r in records):
        warnings.append("Some papers have no exam year, so they are left out of recency.")
    unmarked = sum(r.marks is None for r in records)
    if unmarked:
        warnings.append(f"{unmarked} question(s) have no printed marks.")

    return {
        "papers": papers,
        "questions": len(records),
        "years": sorted({r.year for r in records if r.year}),
        "topics": sorted(topic_rows, key=lambda t: (-t["score"], t["name"])),
        "units": sorted(unit_rows, key=lambda u: (-u["score"], u["name"])),
        "repeated": sorted(repeated, key=lambda g: -g["papers"]),
        "unmapped": [_evidence(r) for r, a in zip(records, assigned, strict=True) if not a],
        "weights": {
            "frequency": weights.frequency,
            "marks": weights.marks,
            "recency": weights.recency,
            "coverage": weights.coverage,
        },
        "warnings": warnings,
    }


def _store(db: Session, run: AnalysisRun, records, topics, assigned, result: dict) -> None:
    """Keep mappings and per-topic numbers as rows for later features."""
    topic_ids = [t.id for t in topics]
    db.execute(
        delete(QuestionTopicMapping).where(
            QuestionTopicMapping.user_id == run.user_id,
            QuestionTopicMapping.topic_id.in_(topic_ids),
        )
    )
    db.execute(delete(TopicStatistic).where(TopicStatistic.subject_id == run.subject_id))
    db.add_all(
        QuestionTopicMapping(user_id=run.user_id, question_id=record.id, topic_id=topic_ids[index])
        for record, indices in zip(records, assigned, strict=True)
        for index in indices
    )
    db.add_all(
        TopicStatistic(
            user_id=run.user_id,
            subject_id=run.subject_id,
            topic_id=row["topic_id"],
            appearances=row["appearances"],
            papers=row["papers"],
            total_marks=row["total_marks"],
            last_year=row["last_year"],
            score=row["score"],
            priority=row["priority"],
        )
        for row in result["topics"]
    )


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
