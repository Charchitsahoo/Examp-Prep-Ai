"""Decide the shape of a paper. Pure functions.

Sections copy the mix of question marks in the latest past paper, scaled to the
requested total. Topics are handed out in proportion to their priority.
"""

from collections import Counter
from dataclasses import dataclass

from ..analysis.stats import Record

MAX_QUESTIONS = 40
DEFAULT_MARKS = (2, 5, 10)


@dataclass(frozen=True)
class Section:
    title: str
    count: int
    marks: float


def _fit(total: float, mix: list[tuple[float, float]]) -> list[tuple[float, int]]:
    """Counts per question size whose sum is as near `total` as possible without passing it.

    mix: (marks per question, share of the paper's marks).
    """
    counts = {marks: int(total * share // marks) for marks, share in mix}
    used = sum(m * c for m, c in counts.items())
    # Fill the gap with whole questions, favouring the sizes most under their share.
    while fitting := [(m, s) for m, s in mix if used + m <= total]:
        marks, _ = max(fitting, key=lambda ms: total * ms[1] - ms[0] * counts[ms[0]])
        counts[marks] += 1
        used += marks
    return [(m, counts[m]) for m in sorted(counts) if counts[m]]


def historical_sections(records: list[Record], total: float) -> tuple[list[Section], str]:
    """Return (sections, where the format came from)."""
    marked = [r for r in records if r.marks and r.marks > 0]
    source = "default format (no past marks available)"
    mix = [(float(m), 1 / len(DEFAULT_MARKS)) for m in DEFAULT_MARKS]
    if marked:
        latest = max(marked, key=lambda r: r.year or 0)
        paper = [r for r in marked if r.document_id == latest.document_id]
        counts = Counter(r.marks for r in paper)
        whole = sum(m * c for m, c in counts.items())
        mix = [(m, m * c / whole) for m, c in counts.items()]
        source = f"based on {latest.filename}"
    fitted = _fit(total, mix)
    if not fitted:  # the total is smaller than any usual question
        fitted = [(total, 1)]
    return [
        Section(f"Section {chr(65 + i)}", count, marks) for i, (marks, count) in enumerate(fitted)
    ], source


def assign_topics(topics: list[dict], slots: int) -> list[dict]:
    """One topic per slot: every topic is used before repeats, important ones repeat more."""
    if not topics or slots < 1:
        return []
    ordered = sorted(topics, key=lambda t: (-t["score"], t["name"]))
    used = Counter()
    chosen = []
    for _ in range(slots):
        best = max(
            range(len(ordered)),
            key=lambda i: ((ordered[i]["score"] + 15) / (used[i] + 1) ** 2, -i),
        )
        used[best] += 1
        chosen.append(ordered[best])
    return chosen
