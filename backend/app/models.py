import enum
import json
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    DDL,
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from .db import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class Vector(UserDefinedType):
    """pgvector's `vector` type. SQLite simply keeps the same text."""

    cache_ok = True

    def get_col_spec(self, **_kw):
        return "vector"

    def bind_processor(self, dialect):
        return lambda value: None if value is None else json.dumps([float(x) for x in value])

    def result_processor(self, dialect, coltype):
        return lambda value: None if value is None else json.loads(value)


# So that schema comparison recognises the column, and new databases can create it.
ischema_names["vector"] = Vector
event.listen(
    Base.metadata,
    "before_create",
    DDL("CREATE EXTENSION IF NOT EXISTS vector").execute_if(dialect="postgresql"),
)


class DocType(enum.StrEnum):
    unclassified = "unclassified"
    syllabus = "syllabus"
    question_paper = "question_paper"
    study_material = "study_material"


class DocStatus(enum.StrEnum):
    uploaded = "uploaded"
    processing = "processing"
    processed = "processed"
    failed = "failed"


class TypeSource(enum.StrEnum):
    """Who decided doc_type. A user's choice is never overwritten."""

    none = "none"
    auto = "auto"
    user = "user"


class JobStatus(enum.StrEnum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class JobKind(enum.StrEnum):
    parse = "parse"
    extract = "extract"
    index = "index"


class ExtractionStatus(enum.StrEnum):
    none = "none"  # not applicable or not started
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class User(Timestamps, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))


class Subject(Timestamps, Base):
    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_subject_user_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str | None] = mapped_column(String(50))


class Document(Timestamps, Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("user_id", "sha256", name="uq_document_user_hash"),
        Index("ix_documents_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    subject_id: Mapped[str | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    page_count: Mapped[int]
    year: Mapped[int | None]
    doc_type: Mapped[DocType] = mapped_column(
        Enum(DocType, native_enum=False, length=32), default=DocType.unclassified
    )
    status: Mapped[DocStatus] = mapped_column(
        Enum(DocStatus, native_enum=False, length=32), default=DocStatus.uploaded
    )
    type_source: Mapped[TypeSource] = mapped_column(
        Enum(TypeSource, native_enum=False, length=16),
        default=TypeSource.none,
        server_default=TypeSource.none.value,
    )
    ocr_pages: Mapped[int] = mapped_column(default=0, server_default="0")
    # Failure reason, or warnings when processing partly succeeded.
    error: Mapped[str | None] = mapped_column(String(500))
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        Enum(ExtractionStatus, native_enum=False, length=16),
        default=ExtractionStatus.none,
        server_default=ExtractionStatus.none.value,
    )
    extraction_error: Mapped[str | None] = mapped_column(String(500))
    index_status: Mapped[ExtractionStatus] = mapped_column(
        Enum(ExtractionStatus, native_enum=False, length=16),
        default=ExtractionStatus.none,
        server_default=ExtractionStatus.none.value,
    )
    index_error: Mapped[str | None] = mapped_column(String(500))
    # Embedding model used, so a model change triggers re-indexing.
    index_model: Mapped[str | None] = mapped_column(String(200))


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("document_id", "page_number", name="uq_page_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    page_number: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    ocr_used: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProcessingJob(Timestamps, Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus, native_enum=False, length=16), default=JobStatus.queued, index=True
    )
    kind: Mapped[JobKind] = mapped_column(
        Enum(JobKind, native_enum=False, length=16),
        default=JobKind.parse,
        server_default=JobKind.parse.value,
    )
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(1000))


class Extracted(Timestamps):
    """Rows extracted from one of a user's documents."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class SyllabusCourse(Extracted, Base):
    __tablename__ = "syllabus_courses"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(300))
    code: Mapped[str | None] = mapped_column(String(50))
    objectives: Mapped[list[str]] = mapped_column(JSON)


class SyllabusUnit(Extracted, Base):
    __tablename__ = "syllabus_units"

    course_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_courses.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[str | None] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    marks: Mapped[float | None]
    position: Mapped[int]


class SyllabusTopic(Extracted, Base):
    __tablename__ = "syllabus_topics"

    unit_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_units.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(300))
    subtopics: Mapped[list[str]] = mapped_column(JSON)
    page: Mapped[int | None]
    position: Mapped[int]
    verified: Mapped[bool]


class ExtractedQuestion(Extracted, Base):
    __tablename__ = "extracted_questions"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("extracted_questions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    number: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text)
    marks: Mapped[float | None]
    section: Mapped[str | None] = mapped_column(String(100))
    question_type: Mapped[str] = mapped_column(String(32))
    page: Mapped[int | None]
    # False when the wording was not found on the cited page.
    verified: Mapped[bool]


class DocumentChunk(Extracted, Base):
    """A retrievable passage and its embedding."""

    __tablename__ = "document_chunks"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    page: Mapped[int | None]
    kind: Mapped[str] = mapped_column(String(32))
    unit: Mapped[str | None] = mapped_column(String(300))
    question_id: Mapped[str | None] = mapped_column(String(36), index=True)
    text: Mapped[str] = mapped_column(Text)
    # Loaded only when asked for; search reads it in the database.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(), deferred=True)


class AnalysisRun(Extracted, Base):
    """One analysis of a subject; the table doubles as its job queue and history."""

    __tablename__ = "analysis_history"

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ExtractionStatus] = mapped_column(
        Enum(ExtractionStatus, native_enum=False, length=16),
        default=ExtractionStatus.queued,
        index=True,
    )
    error: Mapped[str | None] = mapped_column(String(500))
    result: Mapped[dict | None] = mapped_column(JSON)
    fingerprint: Mapped[str | None] = mapped_column(String(64))


class QuestionTopicMapping(Extracted, Base):
    __tablename__ = "question_topic_mappings"
    __table_args__ = (UniqueConstraint("question_id", "topic_id", name="uq_question_topic"),)

    question_id: Mapped[str] = mapped_column(
        ForeignKey("extracted_questions.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True
    )


class TopicStatistic(Extracted, Base):
    __tablename__ = "topic_statistics"

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True
    )
    appearances: Mapped[int]
    papers: Mapped[int]
    total_marks: Mapped[float]
    last_year: Mapped[int | None]
    score: Mapped[float]
    priority: Mapped[str] = mapped_column(String(20))


class ChatMessage(Extracted, Base):
    """One turn of a user's conversation about a subject (or about everything)."""

    __tablename__ = "chat_messages"

    subject_id: Mapped[str | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list[dict]] = mapped_column(JSON)
    tools: Mapped[list[str]] = mapped_column(JSON)


class StudyPlan(Extracted, Base):
    """The student's exam date and daily hours; the timetable is derived from them."""

    __tablename__ = "study_plans"
    __table_args__ = (UniqueConstraint("user_id", "subject_id", name="uq_study_plan_subject"),)

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    exam_date: Mapped[date]
    daily_hours: Mapped[float]


class StudentProgress(Extracted, Base):
    __tablename__ = "student_progress"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_progress_topic"),)

    topic_id: Mapped[str] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"), index=True
    )
    done: Mapped[bool] = mapped_column(default=False)
    difficulty: Mapped[int] = mapped_column(default=2)


class MockStatus(enum.StrEnum):
    ready = "ready"
    in_progress = "in_progress"
    submitted = "submitted"  # answers saved, not yet marked
    evaluated = "evaluated"


class MockTest(Extracted, Base):
    # The planner and mock tests were removed. Their tables stay, so no data is deleted.
    __tablename__ = "mock_tests"

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    total_marks: Mapped[float]
    duration_minutes: Mapped[int]
    difficulty: Mapped[str] = mapped_column(String(10))
    format_source: Mapped[str] = mapped_column(String(300))
    warnings: Mapped[list[str]] = mapped_column(JSON)
    status: Mapped[MockStatus] = mapped_column(
        Enum(MockStatus, native_enum=False, length=16), default=MockStatus.ready
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    late: Mapped[bool] = mapped_column(default=False)
    score: Mapped[float | None]


class MockTestQuestion(Extracted, Base):
    __tablename__ = "mock_test_questions"

    test_id: Mapped[str] = mapped_column(
        ForeignKey("mock_tests.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    section: Mapped[str] = mapped_column(String(100))
    marks: Mapped[float]
    topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL"), index=True
    )
    # Kept by name so results survive a re-extracted syllabus.
    topic_name: Mapped[str] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(20))
    source: Mapped[dict | None] = mapped_column(JSON)
    key_points: Mapped[list[str]] = mapped_column(JSON)


class StudentAnswer(Extracted, Base):
    __tablename__ = "student_answers"

    question_id: Mapped[str] = mapped_column(
        ForeignKey("mock_test_questions.id", ondelete="CASCADE"), unique=True, index=True
    )
    text: Mapped[str] = mapped_column(Text)
    marks_awarded: Mapped[float | None]
    feedback: Mapped[str | None] = mapped_column(Text)
    missing_points: Mapped[list[str] | None] = mapped_column(JSON)
