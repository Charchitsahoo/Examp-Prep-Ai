"""Scoring, kept free of the application so it can be tested on its own."""


def words(text: str) -> list[str]:
    return "".join(c if c.isalnum() else " " for c in text.lower()).split()


def same_text(expected: str, found: str, needed: float = 0.85) -> bool:
    """Most of the expected words appear, allowing small OCR mistakes elsewhere."""
    want, have = words(expected), set(words(found))
    return bool(want) and sum(w in have for w in want) / len(want) >= needed


def match(expected: list[str], found: list[str]) -> dict[int, int]:
    """Pair each expected text with at most one found text."""
    pairs: dict[int, int] = {}
    for i, text in enumerate(expected):
        for j, other in enumerate(found):
            if j not in pairs.values() and same_text(text, other):
                pairs[i] = j
                break
    return pairs


def ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def retrieval_scores(cases: list[tuple[set, list]]) -> dict:
    """cases: (relevant keys, returned keys in rank order) per query."""
    precision, recall, first, rejected = [], [], [], []
    for relevant, returned in cases:
        if not relevant:
            rejected.append(not returned)
            continue
        hits = [key in relevant for key in returned]
        precision.append(sum(hits) / len(hits) if hits else 0.0)
        recall.append(len(relevant & set(returned)) / len(relevant))
        first.append(1 / (hits.index(True) + 1) if any(hits) else 0.0)

    def mean(values):
        return ratio(sum(values), len(values))

    return {
        "recall": mean(recall),
        "context precision": mean(precision),
        "mean reciprocal rank": mean(first),
        "unanswerable queries returning nothing": mean(rejected),
    }
