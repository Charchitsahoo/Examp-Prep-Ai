"""Rule-based document classification and exam-year detection.

Deliberately conservative: when the evidence is weak the document stays
unclassified and the user chooses.
"""

import re

from ..models import DocType

# (pattern, weight); each pattern counts once.
SIGNALS: dict[DocType, list[tuple[str, int]]] = {
    DocType.question_paper: [
        (r"\btime\s*(allowed)?\s*:?\s*\d+(\.\d+)?\s*(hours?|hrs?|minutes)", 3),
        (r"\b(max(imum|\.)?\s*marks|full\s+marks|total\s+marks)\b", 3),
        (r"\b(answer|attempt)\s+(any|all)\b", 3),
        (r"\b(end|mid)[\s-]*(semester|term)\s+(exam|examination)", 2),
        (r"\broll\s*(no|number)\b", 2),
        (r"[\[(]\s*\d{1,2}\s*(marks?)?\s*[\])]", 1),
        (r"(?m)^\s*(q\.?\s*\d+|question\s+\d+)", 2),
    ],
    DocType.syllabus: [
        (r"\bsyllabus\b", 3),
        (r"\b(course|learning)\s+(objectives|outcomes)\b", 3),
        (r"\b(text\s*books?|reference\s+books?)\b", 2),
        (r"\b(unit|module)[\s\-–:]*(\d|[ivx]+\b)", 2),
        (r"\b(credits?|l\s*-?\s*t\s*-?\s*p)\b", 1),
        (r"\bcourse\s+(code|title|content)", 2),
    ],
    DocType.study_material: [
        (r"\b(lecture\s+notes?|chapter\s+\d+|tutorial)\b", 3),
        (r"\b(introduction|summary|exercises)\b", 1),
        (r"\b(for\s+example|in\s+this\s+(chapter|section))\b", 2),
        (r"\b(figure|fig\.)\s*\d", 1),
    ],
}
MIN_SCORE = 5
MIN_MARGIN = 2


def classify(text: str) -> DocType:
    sample = text[:20_000].lower()
    scores = {
        doc_type: sum(weight for pattern, weight in signals if re.search(pattern, sample))
        for doc_type, signals in SIGNALS.items()
    }
    best, second = sorted(scores, key=scores.get, reverse=True)[:2]
    if scores[best] >= MIN_SCORE and scores[best] - scores[second] >= MIN_MARGIN:
        return best
    return DocType.unclassified


_MONTHS = (
    "jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sept?(ember)?|"
    "oct(ober)?|nov(ember)?|dec(ember)?|summer|winter|spring|autumn|fall"
)


def detect_exam_year(first_page: str) -> int | None:
    """Only trust a year written next to a month, season or exam word."""
    pattern = rf"\b(?:{_MONTHS}|exam(?:ination)?s?)\b[\s,/\-–]*(?:\w+[\s,/\-–]+)?((?:19|20)\d\d)\b"
    years = [int(m.group(m.lastindex)) for m in re.finditer(pattern, first_page.lower())]
    return max((y for y in years if 1950 <= y <= 2100), default=None)
