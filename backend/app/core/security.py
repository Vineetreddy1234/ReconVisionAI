"""Password hashing (Argon2id) and JWT access tokens (PyJWT). No custom crypto."""

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# Verified against when the account doesn't exist, so login takes the same time either way.
DUMMY_PASSWORD_HASH = hash_password("timing-equaliser-not-a-real-password")


def create_access_token(user_id: int, expires_delta: timedelta | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    claims = {"sub": str(user_id), "iat": now, "exp": expires_at, "type": "access"}
    return jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    """Return the user id from a valid, unexpired access token, else None."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != "access":
        return None
    try:
        return int(claims["sub"])
    except (TypeError, ValueError):
        return None


def token_problem(token: str) -> str:
    """Why an access token was rejected, for the audit trail only: "expired" or "invalid"."""
    settings = get_settings()
    try:
        jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        return "expired"
    except jwt.PyJWTError:
        return "invalid"
    return "invalid"  # well-formed and signed, but the wrong type or a missing/unknown subject


EMAIL_VERIFICATION_TTL = timedelta(minutes=30)


def create_email_verification_token(email: str, purpose: str = "email_verification") -> str:
    """Proof, for the final step of sign-up or a password reset (``purpose="password_reset"``), that ``email``
    was verified with a one-time code."""
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": email, "iat": now, "exp": now + EMAIL_VERIFICATION_TTL, "type": purpose}
    return jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_email_verification_token(token: str, purpose: str = "email_verification") -> str | None:
    """The verified email from a valid, unexpired token made for ``purpose``, else None."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm], options={"require": ["sub", "exp"]}
        )
    except jwt.PyJWTError:
        return None
    return claims["sub"] if claims.get("type") == purpose else None
