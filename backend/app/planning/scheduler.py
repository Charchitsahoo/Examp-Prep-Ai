"""Build a study timetable. Pure and deterministic: no database, no model.

Time before the exam is split into study days and final revision days. Study time is
shared between unfinished topics in proportion to priority and difficulty.
"""

from dataclasses import dataclass
from datetime import date, timedelta

BLOCK = 15  # minutes
MIN_TOPIC = 30
MAX_DAYS = 180
# Topics never asked before still get some time.
BASE_WEIGHT = 15
DIFFICULTY_FACTOR = {1: 0.7, 2: 1.0, 3: 1.4}
REVISION_SHARE = 0.2
REVISION_BLOCK = 30
MOCK_MINUTES = 180


@dataclass(frozen=True)
class Topic:
    id: str
    name: str
    score: float  # 0-100 priority from the analysis
    difficulty: int = 2  # self-reported, 1 easy to 3 hard
    done: bool = False


def weight(topic: Topic) -> float:
    return (topic.score + BASE_WEIGHT) * DIFFICULTY_FACTOR[topic.difficulty]


def _floor(minutes: float) -> int:
    return int(minutes // BLOCK) * BLOCK


def _share(topics: list[Topic], capacity: int) -> tuple[dict[str, int], list[Topic]]:
    """Minutes per topic, and the topics there is no time for (lowest weight first out)."""
    kept = sorted(topics, key=lambda t: (-weight(t), t.name))
    dropped = []
    while kept and len(kept) * MIN_TOPIC > capacity:
        dropped.append(kept.pop())
    if not kept:
        return {}, dropped
    total = sum(map(weight, kept))
    spare = capacity - len(kept) * MIN_TOPIC
    return {t.id: MIN_TOPIC + _floor(spare * weight(t) / total) for t in kept}, dropped


def build_schedule(topics: list[Topic], start: date, exam: date, daily_hours: float) -> dict:
    """Plan the days from `start` up to the day before the exam."""
    count = min((exam - start).days, MAX_DAYS)
    daily = _floor(daily_hours * 60)
    if count < 1 or daily < MIN_TOPIC:
        return {"days": [], "not_scheduled": [t.name for t in topics if not t.done]}

    revision_days = max(1, round(count * REVISION_SHARE)) if count >= 3 else 0
    study_days = count - revision_days
    # With very little time, keep the last part of the last day for revision.
    reserved = 0 if revision_days else min(daily, max(REVISION_BLOCK, _floor(daily * count * 0.2)))
    minutes, dropped = _share([t for t in topics if not t.done], study_days * daily - reserved)

    days = [{"date": (start + timedelta(i)).isoformat(), "blocks": []} for i in range(count)]

    def add(day: int, kind: str, topic: Topic | None, length: int) -> None:
        days[day]["blocks"].append(
            {
                "kind": kind,
                "topic_id": topic.id if topic else None,
                "title": topic.name if topic else "Mock test practice",
                "minutes": length,
            }
        )

    day, free = 0, daily
    for topic in sorted(topics, key=lambda t: (-weight(t), t.name)):
        left = minutes.get(topic.id, 0)
        while left > 0:
            if free == 0:
                day, free = day + 1, daily
            length = min(left, free)
            add(day, "study", topic, length)
            left, free = left - length, free - length

    # Revision covers finished and scheduled topics, most important first, in rotation.
    revisable = sorted(
        (t for t in topics if t.done or t.id in minutes), key=lambda t: (-weight(t), t.name)
    )
    turn = 0

    def revise(index: int, available: int) -> None:
        nonlocal turn
        while revisable and available >= BLOCK:
            length = min(REVISION_BLOCK, available)
            add(index, "revision", revisable[turn % len(revisable)], length)
            turn += 1
            available -= length

    for index in range(count):
        free = daily - sum(b["minutes"] for b in days[index]["blocks"])
        if index >= study_days:
            mock = _floor(min(MOCK_MINUTES, daily * 0.5))
            add(index, "mock", None, mock)
            turn = 0  # every revision day starts again from the most important topic
            revise(index, free - mock)
        else:
            revise(index, free)

    return {"days": days, "not_scheduled": [t.name for t in dropped]}
