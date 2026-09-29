"""Small in-process limiter for the highest-risk public endpoints.

This is intentionally a baseline, not a distributed quota system. Production with
multiple backend replicas must mirror the same limits at a shared gateway or Redis.
"""

import asyncio
import time
from collections import defaultdict, deque

from fastapi import Request

from src.config import Settings

WINDOW_SECONDS = 60


class RequestRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, key: str, limit: int) -> int | None:
        """Return retry-after seconds when blocked, otherwise None."""
        now = time.monotonic()
        cutoff = now - WINDOW_SECONDS
        async with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return max(1, int(WINDOW_SECONDS - (now - events[0])))
            events.append(now)

            # Bound memory for long-running processes receiving many one-off IPs.
            if len(self._events) > 10_000:
                stale = [bucket for bucket, timestamps in self._events.items() if not timestamps or timestamps[-1] <= cutoff]
                for bucket in stale[:2_000]:
                    self._events.pop(bucket, None)
        return None


def rate_limit_rule(request: Request, settings: Settings) -> tuple[str, int] | None:
    if request.method != "POST":
        return None
    path = request.url.path
    if path.startswith("/api/v1/auth/") and path != "/api/v1/auth/logout":
        bucket = "auth"
        limit = settings.auth_rate_limit_per_minute
    elif path == "/api/v1/chat":
        bucket = "chat"
        limit = settings.chat_rate_limit_per_minute
    elif path == "/api/v1/tts":
        bucket = "tts"
        limit = settings.tts_rate_limit_per_minute
    else:
        return None
    client_ip = request.client.host if request.client else "unknown"
    return f"{bucket}:{client_ip}", limit


request_rate_limiter = RequestRateLimiter()
