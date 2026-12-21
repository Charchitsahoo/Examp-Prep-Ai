"""Shapes the model must return. Descriptions are part of the prompt."""

from typing import Literal

from pydantic import BaseModel, Field

QuestionType = Literal["short_answer", "long_answer", "numerical", "conceptual", "programming"]


class TopicOut(BaseModel):
    name: str
    subtopics: list[str] = Field(default_factory=list)
    page: int = Field(description="Page number where the topic is listed")


class UnitOut(BaseModel):
    number: str | None = Field(None, description="Unit or module number as printed")
    title: str
    marks: float | None = Field(None, description="Only if the syllabus prints it")
    topics: list[TopicOut]


class CourseOut(BaseModel):
    name: str
    code: str | None = None
    learning_objectives: list[str] = Field(default_factory=list)
    units: list[UnitOut]


class SyllabusOut(BaseModel):
    courses: list[CourseOut] = Field(description="One entry per course in the document")


class PartOut(BaseModel):
    label: str = Field(description="For example a, b, i")
    text: str = Field(description="Copied from the paper, not reworded")
    marks: float | None = None
    question_type: QuestionType
    page: int


class QuestionOut(BaseModel):
    number: str = Field(description="As printed, for example 1 or Q3")
    text: str = Field(description="Copied from the paper; empty if the question is only its parts")
    marks: float | None = Field(None, description="Only if printed for this question")
    section: str | None = None
    question_type: QuestionType
    page: int
    parts: list[PartOut] = Field(default_factory=list)


class PaperOut(BaseModel):
    questions: list[QuestionOut]
