from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from .models import DocStatus, DocType, ExtractionStatus, TypeSource

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
SubjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Year = Annotated[int, Field(ge=1950, le=2100)]


class RegisterIn(BaseModel):
    email: EmailStr
    name: Name
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str


class SubjectIn(BaseModel):
    name: SubjectName
    code: str | None = Field(default=None, max_length=50)


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    code: str | None
    created_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    subject_id: str | None
    filename: str
    size_bytes: int
    page_count: int
    year: int | None
    doc_type: DocType
    status: DocStatus
    type_source: TypeSource
    ocr_pages: int
    error: str | None
    extraction_status: ExtractionStatus
    extraction_error: str | None
    index_status: ExtractionStatus
    index_error: str | None
    created_at: datetime


class PageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_number: int
    text: str
    ocr_used: bool


class QuestionRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    parent_id: str | None
    number: str
    text: str
    marks: float | None
    section: str | None
    question_type: str
    page: int | None
    verified: bool
    year: int | None = None
    filename: str = ""


class TopicRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    subtopics: list[str]
    page: int | None
    verified: bool


class UnitRecord(BaseModel):
    id: str
    number: str | None
    title: str
    marks: float | None
    topics: list[TopicRecord]


class CourseRecord(BaseModel):
    id: str
    document_id: str
    filename: str
    name: str
    code: str | None
    objectives: list[str]
    units: list[UnitRecord]


class DocumentPatch(BaseModel):
    """Only the fields present in the request are changed."""

    subject_id: str | None = None
    year: Year | None = None
    doc_type: DocType | None = None


class RecentAnalysis(BaseModel):
    subject_id: str
    name: str
    analysed_at: datetime


class DashboardOut(BaseModel):
    total_documents: int
    question_papers: int
    subjects: int
    progress_percent: int | None = None
    recent_documents: list[DocumentOut]
    recent_analyses: list[RecentAnalysis] = []
