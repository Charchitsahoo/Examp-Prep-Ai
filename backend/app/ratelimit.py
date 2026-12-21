"""Request limits, counted in memory: per process and reset on restart.

Keys are user ids or fixed names, never client addresses, because every request
arrives through the frontend's proxy and so from the same few addresses.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException

from .models import User
from .security import current_user

_hits: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def reset() -> None:
    _hits.clear()


def hit(key: str, limit: int, seconds: int) -> None:
    """Record a request, or refuse it if `limit` were already made in the last `seconds`."""
    now = time.monotonic()
    with _lock:
        times = _hits[key]
        while times and now - times[0] > seconds:
            times.popleft()
        if len(times) >= limit:
            wait = int(seconds - (now - times[0])) + 1
            raise HTTPException(
                429,
                "Too many requests. Please wait a little and try again.",
                headers={"Retry-After": str(wait)},
            )
        times.append(now)


def per_user(name: str, limit: int, seconds: int):
    def dependency(user: User = Depends(current_user)) -> None:
        hit(f"{name}:{user.id}", limit, seconds)

    return Depends(dependency)


def for_everyone(name: str, limit: int, seconds: int):
    def dependency() -> None:
        hit(name, limit, seconds)

    return Depends(dependency)


# Work that spends Gemini quota or a lot of CPU.
ASK = per_user("ask", 30, 600)
GENERATE = per_user("generate", 20, 600)
UPLOAD = per_user("upload", 40, 3600)
