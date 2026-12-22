"""Plain data passed between connectors, the engine and the persistence layer (no ORM here)."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class CheckOutcome(StrEnum):
    FOUND = "FOUND"  # the source returned a public profile for the username
    NOT_FOUND = "NOT_FOUND"  # the source answered and has no such public profile
    FAILED = "FAILED"  # no usable answer (see FailureReason); says nothing about the profile


class FailureReason(StrEnum):
    TIMEOUT = "TIMEOUT"
    NETWORK_ERROR = "NETWORK_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    ACCESS_DENIED = "ACCESS_DENIED"
    SERVER_ERROR = "SERVER_ERROR"
    UNEXPECTED_STATUS = "UNEXPECTED_STATUS"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    RESPONSE_TOO_LARGE = "RESPONSE_TOO_LARGE"
    BLOCKED_DESTINATION = "BLOCKED_DESTINATION"
    UNSUPPORTED_USERNAME = "UNSUPPORTED_USERNAME"
    INTERNAL_ERROR = "INTERNAL_ERROR"


@dataclass(frozen=True)
class ProfileCandidate:
    """What a connector actually observed. Fields it could not obtain stay None; nothing is inferred."""

    username: str
    profile_url: str
    discovery_method: str
    display_name: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    website_url: str | None = None
    location: str | None = None
    public_metadata: dict[str, Any] = field(default_factory=dict)
    # The profile photo's bytes, fetched by the connector for face matching; never stored as a file.
    photo: bytes | None = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class CheckResult:
    """One connector checked one username."""

    input_id: int
    username: str
    connector: str
    outcome: CheckOutcome
    duration_ms: int
    candidates: tuple[ProfileCandidate, ...] = ()
    failure_reason: FailureReason | None = None
