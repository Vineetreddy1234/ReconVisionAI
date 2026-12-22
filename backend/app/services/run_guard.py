import threading
from collections.abc import Iterator
from contextlib import contextmanager

from app.services.errors import ConflictError


class RunGuard:
    """Allows one run per key (e.g. per investigation) at a time; a second concurrent run gets 409.

    ponytail: in-process only; a shared lock (e.g. a DB row) would be needed with several worker processes.
    """

    def __init__(self, busy_message: str) -> None:
        self._busy_message = busy_message
        self._running: set[int] = set()
        self._lock = threading.Lock()

    @contextmanager
    def exclusive(self, key: int) -> Iterator[None]:
        with self._lock:
            if key in self._running:
                raise ConflictError(self._busy_message)
            self._running.add(key)
        try:
            yield
        finally:
            with self._lock:
                self._running.discard(key)

    def is_running(self, key: int) -> bool:
        with self._lock:
            return key in self._running
