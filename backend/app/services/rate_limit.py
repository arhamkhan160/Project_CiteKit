"""Hourly limit per user for AI features that are not saved in the database."""
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, status

from app.auth.dependencies import get_current_user

AI_REQUESTS_PER_HOUR = 30

# ponytail: kept in memory, so it resets on restart and is per server process;
# use a table if the app runs on several
_lock = threading.Lock()
_used: dict[str, deque] = defaultdict(deque)


def limit_ai_use(current_user: dict = Depends(get_current_user)) -> None:
    now = time.monotonic()
    with _lock:
        times = _used[current_user["id"]]
        while times and times[0] < now - 3600:
            times.popleft()
        if len(times) >= AI_REQUESTS_PER_HOUR:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Limit of {AI_REQUESTS_PER_HOUR} AI requests per hour reached. "
                "Try again later.",
            )
        times.append(now)
