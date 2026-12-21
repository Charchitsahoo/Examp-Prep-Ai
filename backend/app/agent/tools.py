"""The tools the agent can choose from. All are read-only and scoped to one user."""

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select

from ..analysis.service import load_records, load_topics
from ..mock import tests as mock_tests
from ..mock.blueprint import assign_topics
from ..models import Document, MockStatus, MockTest, StudyPlan, Subject, SyllabusCourse
from ..planning.questions import important_questions, pick_topics
from ..planning.scheduler import MAX_DAYS
from ..planning.service import latest_analysis, schedule, topic_list
from ..rag.retriever import retrieve
from .state import Context, Findings

TOP_TOPICS = 8
SOURCES_PER_TOPIC = 2


def knowledge_retriever(ctx: Context, query: str) -> Findings:
    hits = retrieve(ctx.db, ctx.user_id, query, subject_id=ctx.subject_id)
    sources = [ctx.cite(h.document_id, h.filename, h.page, h.year, h.text) for h in hits]
    return Findings(sources=sources)


def _subject(ctx: Context) -> Subject | None:
    return ctx.db.get(Subject, ctx.subject_id) if ctx.subject_id else None


NO_SUBJECT = Findings(facts=["No subject is selected. Ask the student to choose one."])


def _result(ctx: Context) -> dict | None:
    """The latest finished analysis of the selected subject."""
    return latest_analysis(ctx.db, ctx.user_id, ctx.subject_id)


NOT_ANALYSED = Findings(
    facts=["This subject has not been analysed. Tell the student to run it on the Analysis page."]
)


def _cite_evidence(ctx: Context, items: list[dict]) -> tuple[str, list]:
    """Cite the most recent questions; return their markers and sources."""
    recent = sorted(items, key=lambda e: e["year"] or 0, reverse=True)[:SOURCES_PER_TOPIC]
    sources = [
        ctx.cite(e["document_id"], e["filename"], e["page"], e["year"], e["text"]) for e in recent
    ]
    return "".join(f"[{s.id}]" for s in sources), sources


def historical_frequency_analyzer(ctx: Context, query: str) -> Findings:
    if not _subject(ctx):
        return NO_SUBJECT
    result = _result(ctx)
    if not result:
        return NOT_ANALYSED
    findings = Findings(facts=[f"Based on {result['papers']} uploaded paper(s)."])
    findings.facts += result["warnings"]
    asked = [t for t in result["topics"] if t["appearances"]]
    for rank, topic in enumerate(asked[:TOP_TOPICS], 1):
        markers, sources = _cite_evidence(ctx, topic["evidence"])
        findings.sources += sources
        findings.facts.append(
            f"Rank {rank}: {topic['name']} ({topic['unit']}), priority {topic['priority']}. "
            f"{topic['explanation']} {markers}"
        )
    never = [t["name"] for t in result["topics"] if not t["appearances"]]
    if never:
        findings.facts.append(f"In the syllabus but not asked yet: {', '.join(never[:20])}.")
    for group in result["repeated"][:TOP_TOPICS]:
        markers, sources = _cite_evidence(ctx, group["occurrences"])
        findings.sources += sources
        findings.facts.append(
            f'Repeated in {group["papers"]} papers: "{group["text"][:200]}" {markers}'
        )
    return findings


def marks_distribution_analyzer(ctx: Context, query: str) -> Findings:
    if not _subject(ctx):
        return NO_SUBJECT
    result = _result(ctx)
    if not result:
        return NOT_ANALYSED
    findings = Findings(facts=list(result["warnings"]))
    for unit in result["units"]:
        evidence = [e for t in result["topics"] if t["unit"] == unit["name"] for e in t["evidence"]]
        markers, sources = _cite_evidence(ctx, evidence)
        findings.sources += sources
        by_year = ", ".join(f"{y}: {m:g}" for y, m in sorted(unit["marks_by_year"].items()))
        findings.facts.append(
            f"{unit['name']}: {unit['total_marks']:g} marks in total, "
            f"{unit['marks_share']:g}% of mapped marks; by year {by_year or 'none'}. {markers}"
        )
    return findings


def syllabus_analyzer(ctx: Context, query: str) -> Findings:
    subject = _subject(ctx)
    if not subject:
        return NO_SUBJECT
    topics, units = load_topics(ctx.db, ctx.user_id, subject)
    if not topics:
        return Findings(facts=["No analysed syllabus is assigned to this subject."])
    findings = Findings()
    documents = {d.id: d for d in ctx.db.scalars(_documents(ctx))}
    courses = _course_documents(ctx, units)
    for unit in units.values():
        names = [t for t in topics if t.unit_id == unit.id]
        if not names:
            continue
        document = documents[courses[unit.course_id]]
        title = f"Unit {unit.number}: {unit.title}" if unit.number else unit.title
        text = f"{title}. Topics: {', '.join(t.name for t in names)}"
        findings.sources.append(
            ctx.cite(document.id, document.filename, names[0].page, document.year, text)
        )
    return findings


def question_paper_analyzer(ctx: Context, query: str) -> Findings:
    if not _subject(ctx):
        return NO_SUBJECT
    records = load_records(ctx.db, ctx.user_id, ctx.subject_id)
    if not records:
        return Findings(facts=["No analysed question papers are assigned to this subject."])
    papers = Counter((r.filename, r.year) for r in records)
    facts = [f"{name} ({year or 'year unknown'}): {n} questions." for (name, year), n in
             sorted(papers.items(), key=lambda p: p[0][1] or 0)]  # fmt: skip
    types = Counter(r.question_type.replace("_", " ") for r in records)
    facts.append("Question types: " + ", ".join(f"{n} {t}" for t, n in types.most_common()) + ".")
    return Findings(facts=facts)


def topic_mapper(ctx: Context, query: str) -> Findings:
    """Which past questions belong to the topic being asked about."""
    if not _subject(ctx):
        return NO_SUBJECT
    result = _result(ctx)
    if not result:
        return NOT_ANALYSED
    words = {w for w in query.lower().split() if len(w) > 2}

    def overlap(topic) -> int:
        text = f"{topic['name']} {topic['unit']}".lower()
        return sum(w in text for w in words)

    matches = sorted((t for t in result["topics"] if overlap(t)), key=overlap, reverse=True)[:4]
    if not matches:
        return Findings(facts=["No syllabus topic name matches the request."])
    findings = Findings()
    for topic in matches:
        if not topic["evidence"]:
            findings.facts.append(f"{topic['name']}: no past question found.")
        for e in topic["evidence"][:6]:
            source = ctx.cite(e["document_id"], e["filename"], e["page"], e["year"], e["text"])
            findings.sources.append(source)
            findings.facts.append(f"Past question on {topic['name']}: [{source.id}]")
    return findings


def _documents(ctx: Context):
    return select(Document).where(Document.user_id == ctx.user_id)


def _course_documents(ctx: Context, units: dict) -> dict:
    rows = ctx.db.scalars(
        select(SyllabusCourse).where(
            SyllabusCourse.id.in_([u.course_id for u in units.values()]),
            SyllabusCourse.user_id == ctx.user_id,
        )
    )
    return {c.id: c.document_id for c in rows}


PLAN_DAYS_SHOWN = 14
DEFAULT_HOURS = 3


def study_plan_generator(ctx: Context, query: str) -> Findings:
    """A preview of a timetable. Saving one is done on the Planner page."""
    subject = _subject(ctx)
    if not subject:
        return NO_SUBJECT
    saved = ctx.db.scalar(
        select(StudyPlan).where(
            StudyPlan.user_id == ctx.user_id, StudyPlan.subject_id == subject.id
        )
    )
    today = date.today()
    if ctx.days:
        exam = today + timedelta(days=min(max(ctx.days, 1), MAX_DAYS))
    elif saved and saved.exam_date > today:
        exam = saved.exam_date
    else:
        return Findings(facts=["Ask the student for the exam date and daily study hours."])
    topics, warnings = topic_list(ctx.db, ctx.user_id, subject)
    if not topics:
        return Findings(facts=warnings)
    hours = ctx.hours or (saved.daily_hours if saved else None)
    findings = Findings(facts=warnings)
    if not hours:
        hours = DEFAULT_HOURS
        findings.facts.append(f"Daily hours were not given: assumed {DEFAULT_HOURS} hours.")
    hours = min(max(hours, 0.5), 16)
    built = schedule(topics, exam, hours, today)
    findings.facts.append(
        f"Proposed plan: exam on {exam}, {hours:g} hours a day. It is not saved; "
        "the student can save it on the Planner page."
    )
    for number, day in enumerate(built["days"][:PLAN_DAYS_SHOWN], 1):
        blocks = "; ".join(
            f"{'' if b['kind'] == 'mock' else b['kind'] + ' '}{b['title']} {b['minutes']} min"
            for b in day["blocks"]
        )
        findings.facts.append(f"Day {number} ({day['date']}): {blocks}")
    if built["not_scheduled"]:
        findings.facts.append("No time for: " + ", ".join(built["not_scheduled"]))
    result = _result(ctx)
    for topic in result["topics"][:3] if result else []:
        if topic["evidence"]:
            markers, sources = _cite_evidence(ctx, topic["evidence"])
            findings.sources += sources
            findings.facts.append(f"Why {topic['name']}: {topic['explanation']} {markers}")
    return findings


def important_question_generator(ctx: Context, query: str) -> Findings:
    if not _subject(ctx):
        return NO_SUBJECT
    result = _result(ctx)
    if not result:
        return NOT_ANALYSED
    words = {w for w in query.lower().split() if len(w) > 3}
    named = [t for t in result["topics"] if any(w in t["name"].lower() for w in words)]
    topics = pick_topics(result, [t["topic_id"] for t in named])
    ctx.db.commit()  # the model call is slow
    types = ["short_answer", "long_answer", "numerical", "conceptual", "programming"]
    made = important_questions(topics, types, 5)
    findings = Findings(facts=[made["warning"]] if made["warning"] else [])
    for item in made["previous"][:8]:
        source = ctx.cite(
            item["document_id"], item["filename"], item["page"], item["year"], item["text"]
        )
        findings.sources.append(source)
        findings.facts.append(f"Previously asked ({item['topic']}): [{source.id}]")
    for item in made["generated"]:
        label = "Rephrased from a past question" if item["source"] else "AI-generated practice"
        findings.facts.append(f"{label}, not a past paper ({item['topic']}): {item['text']}")
    return findings


DEFAULT_TEST_MARKS = 50


def mock_test_generator(ctx: Context, query: str) -> Findings:
    """The shape a mock paper would take. Tests are created on the Mock tests page."""
    subject = _subject(ctx)
    if not subject:
        return NO_SUBJECT
    topics, warnings = mock_tests.topics_for_test(ctx.db, ctx.user_id, subject, [])
    if not topics:
        return Findings(facts=warnings)
    sections, source = mock_tests.format_for(ctx.db, ctx.user_id, subject.id, DEFAULT_TEST_MARKS)
    findings = Findings(facts=warnings)
    findings.facts.append(
        "No test has been created. The student creates and takes one on the Mock tests page."
    )
    findings.facts.append(
        f"A {DEFAULT_TEST_MARKS}-mark paper {source} would have: "
        + "; ".join(f"{s.title}: {s.count} x {s.marks:g} marks" for s in sections)
    )
    slots = sum(s.count for s in sections)
    names = Counter(t["name"] for t in assign_topics(topics, slots))
    findings.facts.append("Topics it would draw on: " + ", ".join(names))
    return findings


def answer_evaluator(ctx: Context, query: str) -> Findings:
    """Results of marked mock tests. Marking itself happens when a test is submitted."""
    if not _subject(ctx):
        return NO_SUBJECT
    test = ctx.db.scalar(
        select(MockTest)
        .where(
            MockTest.user_id == ctx.user_id,
            MockTest.subject_id == ctx.subject_id,
            MockTest.status == MockStatus.evaluated,
        )
        .order_by(MockTest.created_at.desc())
        .limit(1)
    )
    if not test:
        return Findings(facts=["No marked mock test yet. Answers are marked on submission."])
    score, topics = mock_tests.performance(ctx.db, test)
    findings = Findings(facts=[f"Latest mock test: {score:g} of {test.total_marks:g} marks."])
    for row in topics:
        weak = " (weak)" if row["weak"] else ""
        findings.facts.append(
            f"{row['topic']}: {row['awarded']:g}/{row['maximum']:g}, {row['percent']}%{weak}"
        )
    return findings


# Name -> (function, description shown to the planner).
TOOLS = {
    "knowledge_retriever": (
        knowledge_retriever,
        "Search the text of uploaded documents. Use for explanations and content questions.",
    ),
    "historical_frequency_analyzer": (
        historical_frequency_analyzer,
        "Ranked important topics and repeated questions from past papers.",
    ),
    "marks_distribution_analyzer": (
        marks_distribution_analyzer,
        "Marks and weightage per syllabus unit and year.",
    ),
    "topic_mapper": (topic_mapper, "Past questions asked on a particular topic or unit."),
    "syllabus_analyzer": (syllabus_analyzer, "The syllabus units and topics."),
    "question_paper_analyzer": (
        question_paper_analyzer,
        "Overview of the uploaded papers: years, question counts and types.",
    ),
    "study_plan_generator": (
        study_plan_generator,
        "A day-by-day study timetable up to the exam. Use to prepare or plan.",
    ),
    "important_question_generator": (
        important_question_generator,
        "Likely-useful past questions and new practice questions.",
    ),
    "mock_test_generator": (
        mock_test_generator,
        "The format and topics a mock exam would have.",
    ),
    "answer_evaluator": (
        answer_evaluator,
        "The student's marks and weak topics from their latest mock test.",
    ),
}
