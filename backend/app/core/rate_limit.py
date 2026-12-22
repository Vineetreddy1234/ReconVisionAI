"""Small in-memory sliding-window rate limits (no Redis, no third-party service).

ponytail: per-process memory, so limits reset on restart and are not shared between workers; fine for the
single local uvicorn process. Move the counters to SQLite (or a shared store) before running several workers.
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from app.core.config import get_settings
from app.services.errors import RateLimitedError


class RateLimitExceeded(RateLimitedError):
    def __init__(self, detail: str, retry_after: int) -> None:
        super().__init__(detail)
        self.retry_after = retry_after


class SlidingWindow:
    """Counts events per key over the last `window` seconds."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, key: str, window: float, now: float) -> deque[float]:
        events = self._events[key]
        while events and now - events[0] >= window:
            events.popleft()
        if not events:
            del self._events[key]  # keeps memory bounded by recent activity
            return deque()
        return events

    def retry_after(self, key: str, limit: int, window: float, now: float | None = None) -> int:
        """0 if another event is allowed, else whole seconds until the oldest counted event ages out."""
        now = time.monotonic() if now is None else now
        with self._lock:
            events = self._trim(key, window, now)
            return 0 if len(events) < limit else max(1, math.ceil(window - (now - events[0])))

    def hit(self, key: str, now: float | None = None) -> None:
        with self._lock:
            self._events[key].append(time.monotonic() if now is None else now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


login_failures = SlidingWindow()  # keys "ip:<addr>", "account:<user id>" and "name:<unknown email/username>"
requests = SlidingWindow()  # keys "<bucket>:<ip or user id>"


def reset_all() -> None:
    """Tests start from a clean slate."""
    login_failures.reset()
    requests.reset()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce(bucket: str, subject: str, limit: int, window: float, message: str) -> None:
    """Count one request for (bucket, subject); raise 429 when the limit is reached."""
    key = f"{bucket}:{subject}"
    wait = requests.retry_after(key, limit, window)
    if wait:
        raise RateLimitExceeded(f"{message} Please try again in {wait} seconds.", wait)
    requests.hit(key)


def per_ip(bucket: str):  # noqa: ANN201 - a FastAPI dependency
    """Dependency: limit unauthenticated auth endpoints (sign-up, password reset) per client IP."""

    def dependency(request: Request) -> None:
        settings = get_settings()
        enforce(bucket, client_ip(request), settings.auth_requests_per_ip, settings.auth_request_window_seconds, "Too many requests.")

    return Depends(dependency)


def per_user(bucket: str, setting: str, window: float):  # noqa: ANN201 - a FastAPI dependency
    """Dependency: limit an expensive action per authenticated user (runs after authentication)."""
    from app.core.dependencies import get_current_user  # noqa: PLC0415 - avoids an import cycle

    def dependency(request: Request, user=Depends(get_current_user)) -> None:  # noqa: ANN001, B008
        enforce(bucket, f"user-{user.id}", getattr(get_settings(), setting), window, "Too many requests.")

    return Depends(dependency)
