from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import CorrelationType, EvidenceType, ReviewStatus
from app.schemas.common import UtcDatetime

VERIFICATION_NOTICE = "Potential correlation. Requires human verification; not an identity match."

SubjectType = Literal["USERNAME_INPUT", "PROFILE", "IMAGE", "FACE", "SIMILARITY_RESULT"]


class ReviewRequest(BaseModel):
    """Only the review status can be changed. ACCEPTED means "useful for this investigation", never "same person"."""

    model_config = ConfigDict(extra="forbid")

    status: ReviewStatus


class SubjectRef(BaseModel):
    type: SubjectType
    id: int


class SourceInfo(BaseModel):
    id: int
    name: str


class EvidenceResponse(BaseModel):
    """An observed item with provenance: what it is, where it came from, when it was observed."""

    id: int
    investigation_id: int
    evidence_type: EvidenceType
    status: ReviewStatus
    reviewed_at: UtcDatetime | None
    subject: SubjectRef = Field(description="The record this evidence references (never a copy of it)")
    title: str
    description: str | None
    url: str | None
    sha256: str | None
    source: SourceInfo | None
    details: dict[str, Any]
    observed_at: UtcDatetime
    created_at: UtcDatetime
    updated_at: UtcDatetime


class EvidenceListResponse(BaseModel):
    items: list[EvidenceResponse]
    total: int
    limit: int
    offset: int


class EvidenceRef(BaseModel):
    id: int
    evidence_type: EvidenceType
    title: str
    url: str | None
    status: ReviewStatus


class CorrelationResponse(BaseModel):
    id: int
    investigation_id: int
    correlation_type: CorrelationType
    directed: bool = Field(description="False for symmetric types, stored once with the lower evidence id first")
    evidence_a: EvidenceRef
    evidence_b: EvidenceRef
    strength: float = Field(ge=0, le=1, description="Strength of the observed relationship, not a probability of identity")
    explanation: str
    details: dict[str, Any]
    status: ReviewStatus
    reviewed_at: UtcDatetime | None
    notice: str = VERIFICATION_NOTICE
    created_at: UtcDatetime
    updated_at: UtcDatetime


class CorrelationListResponse(BaseModel):
    items: list[CorrelationResponse]
    total: int
    limit: int
    offset: int


class CorrelationRunResponse(BaseModel):
    investigation_id: int
    evidence_total: int
    evidence_created: int
    evidence_updated: int
    evidence_removed: int = Field(description="Unreviewed evidence whose subject no longer qualifies")
    correlations_total: int
    correlations_created: int
    correlations_existing: int = Field(description="Stored before this run and still produced (updated + unchanged)")
    correlations_updated: int
    correlations_unchanged: int
    correlations_removed: int = Field(description="Unreviewed correlations that no rule produces any more")
    by_type: dict[str, int]
    similarity_threshold: float
    duration_ms: int
    notice: str = VERIFICATION_NOTICE
