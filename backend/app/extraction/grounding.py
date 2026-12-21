"""Check model output against the page text, so nothing invented is trusted."""

import re

MIN_OVERLAP = 0.8


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def is_grounded(text: str, pages: dict[int, str], page: int) -> bool:
    """True if nearly all the words are on the cited page (or run onto the next)."""
    wanted = _words(text)
    if not wanted or page not in pages:
        return False
    available = set(_words(pages[page] + " " + pages.get(page + 1, "")))
    return sum(word in available for word in wanted) / len(wanted) >= MIN_OVERLAP


def grounded_marks(marks: float | None, pages: dict[int, str], page: int) -> float | None:
    """Keep a marks value only if that number is printed on the page or the next."""
    if marks is None or marks <= 0:
        return None
    text = pages.get(page, "") + " " + pages.get(page + 1, "")
    printed = {float(n) for n in re.findall(r"(?<![\d.])\d+(?:\.\d+)?(?![\d.])", text)}
    return marks if marks in printed else None
