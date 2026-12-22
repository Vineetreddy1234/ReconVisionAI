from typing import Any, Literal

from pydantic import BaseModel, Field

from app.osint.models import FailureReason
from app.schemas.common import UtcDatetime

PlatformStatusKind = Literal["FOUND", "NOT_FOUND", "UNAVAILABLE", "NOT_SUPPORTED"]


class PlatformCatalogItem(BaseModel):
    key: str
    platform: str
    source_type: str
    discovery_mode: str
    configured: bool
    enabled_in_investigations: bool
    setup_hint: str | None = None


class PlatformCatalogResponse(BaseModel):
    items: list[PlatformCatalogItem]
    total: int


class UniversalSearchRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100, description="Username to search across platforms")
    connectors: list[str] | None = Field(default=None, max_length=30, description="Optional subset of platform keys")


class PlatformSearchStatus(BaseModel):
    connector: str
    platform: str
    source_type: str
    discovery_mode: str
    status: PlatformStatusKind
    failure_reason: FailureReason | None = None
    message: str
    duration_ms: int
    profile_count: int
    direct_url: str | None = None


class UniversalProfileResult(BaseModel):
    platform: str
    connector: str
    username: str
    display_name: str | None = None
    profile_url: str
    bio: str | None = None
    location: str | None = None
    website_url: str | None = None
    avatar_url: str | None = None
    discovery_method: str
    match_type: Literal["EXACT", "SIMILAR"]
    public_metadata: dict[str, Any] = Field(default_factory=dict)


class UniversalSearchResponse(BaseModel):
    username: str
    searched_at: UtcDatetime
    total_platforms: int
    found_count: int
    not_found_count: int
    unavailable_count: int
    not_supported_count: int
    duplicates_removed: int
    platform_statuses: list[PlatformSearchStatus]
    profiles: list[UniversalProfileResult]
