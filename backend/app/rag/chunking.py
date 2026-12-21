"""Split documents along their structure: questions, syllabus units, or paragraphs.

A chunk never crosses a page boundary for free text, so each citation has one page.
"""

import re
from dataclasses import dataclass

MAX_CHARS = 1000
OVERLAP_CHARS = 150


@dataclass
class Chunk:
    text: str
    page: int | None
    kind: str  # "question", "syllabus_unit" or "text"
    unit: str | None = None
    question_id: str | None = None


def _pieces(text: str) -> list[str]:
    """Lines, with any over-long line split at sentence ends."""
    pieces = []
    for line in filter(None, (line.strip() for line in text.splitlines())):
        for sentence in [line] if len(line) <= MAX_CHARS else re.split(r"(?<=[.?!])\s+", line):
            pieces += [sentence[i : i + MAX_CHARS] for i in range(0, len(sentence), MAX_CHARS)]
    return pieces


def page_chunks(pages: dict[int, str]) -> list[Chunk]:
    chunks = []
    for number, text in sorted(pages.items()):
        current: list[str] = []
        size = 0
        for piece in _pieces(text):
            if current and size + len(piece) > MAX_CHARS:
                chunks.append(Chunk("\n".join(current), number, "text"))
                # Repeat the last line so a thought split across chunks is findable.
                tail = current[-1] if len(current[-1]) <= OVERLAP_CHARS else None
                current, size = ([tail], len(tail)) if tail else ([], 0)
            current.append(piece)
            size += len(piece) + 1
        if current:
            chunks.append(Chunk("\n".join(current), number, "text"))
    return chunks


def question_chunks(questions: list) -> list[Chunk]:
    """One chunk per question, keeping its sub-questions with it."""
    parts: dict[str, list] = {}
    for question in questions:
        if question.parent_id:
            parts.setdefault(question.parent_id, []).append(question)

    def line(q) -> str:
        marks = f" ({q.marks:g} marks)" if q.marks else ""
        return f"{q.number}. {q.text}{marks}"

    chunks = []
    for root in (q for q in questions if not q.parent_id):
        children = [p for p in parts.get(root.id, []) if p.verified]
        own = [root] if root.text and root.verified else []
        if not own and not children:
            continue
        text = "\n".join(line(q) for q in own + children)
        chunks.append(
            Chunk(text, root.page or (children and children[0].page) or None, "question",
                  question_id=root.id)
        )  # fmt: skip
    return chunks


def syllabus_chunks(courses: list, units: list, topics: list) -> list[Chunk]:
    names = {c.id: " ".join(filter(None, [c.code, c.name])) for c in courses}
    chunks = []
    for unit in units:
        own = [t for t in topics if t.unit_id == unit.id and t.verified]
        if not own:
            continue
        title = f"Unit {unit.number}: {unit.title}" if unit.number else unit.title
        lines = [t.name + (f" ({', '.join(t.subtopics)})" if t.subtopics else "") for t in own]
        marks = f"\nMarks: {unit.marks:g}" if unit.marks else ""
        text = f"{names.get(unit.course_id, '')}\n{title}\nTopics: {'; '.join(lines)}{marks}"
        chunks.append(Chunk(text.strip(), own[0].page, "syllabus_unit", unit=title[:300]))
    return chunks
