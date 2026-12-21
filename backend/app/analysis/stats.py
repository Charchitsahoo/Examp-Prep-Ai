"""Every number shown to the student is computed here from extracted records.

Pure functions: no database, no model.
"""

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    """One examinable question (a sub-question, or a question without marked parts)."""

    id: str
    document_id: str
    filename: str
    year: int | None
    page: int | None
    number: str
    text: str
    marks: float | None
    question_type: str


@dataclass(frozen=True)
class Weights:
    frequency: float = 0.35
    marks: float = 0.25
    recency: float = 0.20
    coverage: float = 0.20
    half_life_years: float = 2.0


PRIORITY_BANDS = ((75, "Very High"), (55, "High"), (35, "Medium"), (0, "Low"))


def priority_label(score: float, appearances: int) -> str:
    if not appearances:
        return "Not yet asked"
    return next(label for floor, label in PRIORITY_BANDS if score >= floor)


def summarise(records: list[tuple[Record, float]]) -> dict:
    """Totals for one group. Each record comes with its share (1/number of topics)."""
    marked = [(r.marks, share) for r, share in records if r.marks is not None]
    total = sum(marks * share for marks, share in marked)
    weight = sum(share for _, share in marked)
    years = sorted({r.year for r, _ in records if r.year})
    return {
        "appearances": len(records),
        "papers": len({r.document_id for r, _ in records}),
        "years": years,
        "last_year": years[-1] if years else None,
        "total_marks": round(total, 2),
        "average_marks": round(total / weight, 2) if weight else None,
    }


def score_groups(
    groups: dict[str, dict], total_papers: int, latest_year: int | None, weights: Weights
) -> None:
    """Add score (0-100), its components (0-1) and a priority label to each summary."""
    most_often = max((g["appearances"] for g in groups.values()), default=0)
    most_marks = max((g["total_marks"] for g in groups.values()), default=0)
    total_weight = weights.frequency + weights.marks + weights.recency + weights.coverage
    for group in groups.values():
        recency = 0.0
        if group["last_year"] and latest_year:
            recency = 0.5 ** ((latest_year - group["last_year"]) / weights.half_life_years)
        parts = {
            "frequency": group["appearances"] / most_often if most_often else 0.0,
            "marks": group["total_marks"] / most_marks if most_marks else 0.0,
            "recency": recency,
            "coverage": group["papers"] / total_papers if total_papers else 0.0,
        }
        score = sum(getattr(weights, name) * value for name, value in parts.items())
        group["score"] = round(100 * score / total_weight, 1) if group["appearances"] else 0.0
        group["components"] = {name: round(value, 3) for name, value in parts.items()}
        group["priority"] = priority_label(group["score"], group["appearances"])


def explain(group: dict, total_papers: int) -> str:
    if not group["appearances"]:
        return "Listed in the syllabus but not found in the uploaded question papers."
    text = (
        f"Appeared in {group['papers']} of {total_papers} uploaded paper(s), "
        f"{group['appearances']} question(s)."
    )
    if group["average_marks"] is not None:
        text += f" Total marks {group['total_marks']:g}, average {group['average_marks']:g}."
    if group["last_year"]:
        text += f" Most recently in {group['last_year']}."
    return text


def marks_by_unit_and_year(
    mapped: list[tuple[Record, str, float]],
) -> dict[str, dict[int, float]]:
    """{unit_id: {year: marks}} from (record, unit_id, share) triples."""
    table: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for record, unit_id, share in mapped:
        if record.year and record.marks is not None:
            table[unit_id][record.year] += record.marks * share
    return {u: {y: round(m, 2) for y, m in years.items()} for u, years in table.items()}


def cluster(vectors: list[list[float]], texts: list[str], threshold: float) -> list[list[int]]:
    """Group near-identical questions. Vectors must be comparable by cosine similarity.

    A question joins a group only if it is close to the group's first member, which
    avoids chains of slightly-similar questions merging unrelated ones.
    """

    def norm(v):
        length = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / length for x in v]

    unit = [norm(v) for v in vectors]
    plain = [" ".join(t.lower().split()) for t in texts]
    groups: list[list[int]] = []
    for i, vector in enumerate(unit):
        for group in groups:
            first = group[0]
            similarity = sum(a * b for a, b in zip(vector, unit[first], strict=True))
            if plain[i] == plain[first] or similarity >= threshold:
                group.append(i)
                break
        else:
            groups.append([i])
    return groups
