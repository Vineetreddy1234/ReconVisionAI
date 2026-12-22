"""Six-digit one-time email codes for sign-up and password reset.

Only an HMAC of each code is kept. A code expires after CODE_TTL_SECONDS, is burned after MAX_ATTEMPTS
wrong guesses, and a new one can be requested every RESEND_AFTER_SECONDS: at most 5 guesses a minute
against a 1-in-a-million code.

ponytail: pending codes live in process memory, so they are lost on restart and not shared between
workers. Fine for the single local uvicorn process; move them to a table before running several workers.
"""

import hashlib
import hmac
import math
import secrets
import threading
import time
from dataclasses import dataclass
from enum import StrEnum

from app.core.config import get_settings
from app.services.errors import RateLimitedError

CODE_TTL_SECONDS = 10 * 60
RESEND_AFTER_SECONDS = 60
MAX_ATTEMPTS = 5


class OtpPurpose(StrEnum):
    REGISTER = "register"
    PASSWORD_RESET = "password_reset"
    EMAIL_CHANGE = "email_change"


@dataclass
class _Pending:
    digest: bytes
    sent_at: float
    attempts: int = 0


_pending: dict[tuple[OtpPurpose, str], _Pending] = {}
_lock = threading.Lock()


def _digest(purpose: OtpPurpose, email: str, code: str) -> bytes:
    key = get_settings().jwt_secret_key.encode()
    return hmac.new(key, f"{purpose}:{email}:{code}".encode(), hashlib.sha256).digest()


def issue_code(purpose: OtpPurpose, email: str, now: float | None = None) -> str:
    """Create a code for (purpose, email), replacing any earlier one. Raises RateLimitedError on resend spam."""
    now = time.monotonic() if now is None else now
    with _lock:
        for key in [k for k, p in _pending.items() if now - p.sent_at > CODE_TTL_SECONDS]:
            del _pending[key]  # keeps the dict bounded by what was requested in the last TTL
        current = _pending.get((purpose, email))
        if current is not None and now - current.sent_at < RESEND_AFTER_SECONDS:
            wait = math.ceil(RESEND_AFTER_SECONDS - (now - current.sent_at))
            raise RateLimitedError(f"Please wait {wait} seconds before requesting another code")
        code = f"{secrets.randbelow(1_000_000):06d}"
        _pending[(purpose, email)] = _Pending(_digest(purpose, email, code), now)
    return code


def verify_code(purpose: OtpPurpose, email: str, code: str, now: float | None = None) -> bool:
    """True once for the right, unexpired code (which is then used up); False otherwise."""
    now = time.monotonic() if now is None else now
    key = (purpose, email)
    with _lock:
        current = _pending.get(key)
        if current is None:
            return False
        if now - current.sent_at > CODE_TTL_SECONDS:
            del _pending[key]
            return False
        if hmac.compare_digest(current.digest, _digest(purpose, email, code)):
            del _pending[key]
            return True
        current.attempts += 1
        if current.attempts >= MAX_ATTEMPTS:
            del _pending[key]
        return False


def forget(purpose: OtpPurpose, email: str) -> None:
    """Drop a pending code, e.g. when its email could not be delivered (so a resend isn't blocked)."""
    with _lock:
        _pending.pop((purpose, email), None)


def reset() -> None:
    """Forget every pending code (tests)."""
    with _lock:
        _pending.clear()
