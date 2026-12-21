"""State passed between graph nodes, and the evidence an answer may cite."""

import operator
from dataclasses import dataclass, field
from typing import Annotated, TypedDict

from sqlalchemy.orm import Session

MAX_EVIDENCE_CHARS = 1200


@dataclass(frozen=True)
class Source:
    """One citable passage. `id` is the marker the model must use, e.g. S3."""

    id: str
    document_id: str
    filename: str
    page: int | None
    year: int | None
    text: str


@dataclass
class Findings:
    """What one tool returned."""

    facts: list[str] = field(default_factory=list)  # computed statistics or notes
    sources: list[Source] = field(default_factory=list)


@dataclass
class Context:
    """Set by the server for one request. The model never chooses these values."""

    db: Session
    user_id: str
    subject_id: str | None
    days: int | None = None
    hours: float | None = None
    _sources: dict = field(default_factory=dict)

    def cite(self, document_id, filename, page, year, text) -> Source:
        """Register a passage once and return it with its marker."""
        key = (document_id, page, text)
        if key not in self._sources:
            self._sources[key] = Source(
                f"S{len(self._sources) + 1}",
                document_id,
                filename,
                page,
                year,
                text[:MAX_EVIDENCE_CHARS],
            )
        return self._sources[key]


class AgentState(TypedDict, total=False):
    question: str
    history: list[tuple[str, str]]  # (role, content), oldest first
    search_query: str
    days: int | None
    hours: float | None
    pending: list[str]  # tools still to run
    used: Annotated[list[str], operator.add]
    facts: Annotated[list[str], operator.add]
    sources: Annotated[list[Source], operator.add]
    errors: Annotated[list[str], operator.add]
    answer: str
    citations: list[Source]
    insufficient: bool
    attempts: int
    feedback: str
