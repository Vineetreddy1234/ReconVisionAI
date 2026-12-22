from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import InvestigationStatus
from app.osint.models import CheckOutcome, FailureReason
from app.schemas.common import UtcDatetime


class CheckResponse(BaseModel):
    """One connector's answer for one username."""

    input_id: int
    username: str
    connector: str
    platform: str
    outcome: CheckOutcome
    failure_reason: FailureReason | None
    duration_ms: int
    checked_at: UtcDatetime | None = None


class ConnectorSummary(BaseModel):
    connector: str
    platform: str
    found: int
    not_found: int
    failed: int


class DiscoveryRunResponse(BaseModel):
    investigation_id: int
    investigation_status: InvestigationStatus
    status: Literal["COMPLETED", "PARTIAL", "FAILED"] = Field(
        description="COMPLETED: every check got an answer; PARTIAL: some failed; FAILED: all failed"
    )
    usernames_processed: int
    connectors_run: int
    checks_run: int
    found: int
    not_found: int
    failed: int
    new_profiles: int
    updated_profiles: int
    results: list[CheckResponse]


class DiscoverRequest(BaseModel):
    """Optional body of POST /discover: which of the enabled sources to search (default: every one set up)."""

    connectors: list[str] | None = Field(default=None, max_length=20, description='Connector keys, e.g. ["github", "linkedin"]')


class SourceOption(BaseModel):
    key: str
    platform: str
    configured: bool = Field(description="False when the source needs setup first (see setup_hint)")
    setup_hint: str | None


class DiscoveryStatusResponse(BaseModel):
    investigation_id: int
    investigation_status: InvestigationStatus
    status: Literal["NOT_RUN", "RUNNING", "COMPLETED", "PARTIAL", "FAILED"]
    username_inputs: int
    searched_inputs: int
    profiles_found: int
    found: int
    not_found: int
    failed: int
    last_discovered_at: UtcDatetime | None
    connectors: list[ConnectorSummary]
    checks: list[CheckResponse]
    sources: list[SourceOption] = Field(default_factory=list, description="Sources that can be chosen for a discovery run")


class SourceRef(BaseModel):
    id: int
    name: str


class ProfileResponse(BaseModel):
    """A potential public profile (username match). Not a confirmed identity."""

    id: int
    platform: str
    connector: str | None
    source: SourceRef
    username: str
    display_name: str | None
    profile_url: str
    bio: str | None
    location: str | None
    website_url: str | None
    avatar_url: str | None
    discovery_method: str | None
    searched_username: str | None
    input_id: int | None
    discovered_at: UtcDatetime
    last_seen_at: UtcDatetime | None
    # EXACT: the login is the searched username; SIMILAR: a login that contains it (GitHub user search).
    match_type: Literal["EXACT", "SIMILAR"] | None = None


class ProfileDetailResponse(ProfileResponse):
    public_metadata: dict[str, Any]


class ProfileListResponse(BaseModel):
    items: list[ProfileResponse]
    total: int
    limit: int
    offset: int



class ComparedProfile(BaseModel):
    """A discovered profile and how it compared with one uploaded image."""

    profile_id: int
    platform: str
    username: str
    display_name: str | None
    profile_url: str
    avatar_url: str | None
    bio: str | None
    location: str | None
    website_url: str | None
    searched_username: str | None
    match_type: Literal["EXACT", "SIMILAR"] | None
    result: Literal["MATCH", "NO_MATCH", "NOT_COMPARED"] = Field(
        description="NOT_COMPARED: the profile has no usable photo (none, or found before matching existed)"
    )
    reason: Literal["SAME_PICTURE", "FACE"] | None = Field(description="Why it matched: same picture, or a similar face")
    score: float | None = Field(description="Best face similarity (0-1) when faces were compared")


class ImageProfileMatches(BaseModel):
    image_id: int
    file_name: str
    profiles: list[ComparedProfile] = Field(description="Every discovered profile, matches first")


class ProfileMatchRunResponse(BaseModel):
    images: list[ImageProfileMatches]
    profiles_compared: int = Field(description="Discovered profiles whose photo could be compared")
    profiles_not_checked: int = Field(description="Profiles found before photo matching existed; run discovery again")
