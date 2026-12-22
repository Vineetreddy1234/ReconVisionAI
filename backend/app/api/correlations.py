from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.models import SYMMETRIC_TYPES, Correlation, CorrelationType, Evidence, EvidenceType, ReviewStatus
from app.core.dependencies import CurrentUser, DbSession
from app.schemas.correlation import (
    CorrelationListResponse,
    CorrelationResponse,
    CorrelationRunResponse,
    EvidenceListResponse,
    EvidenceRef,
    EvidenceResponse,
    ReviewRequest,
    SourceInfo,
    SubjectRef,
)
from app.services import correlation_service, evidence_service
from app.services.embedding_service import EmbeddingPipeline, get_embedding_pipeline
from app.services import timeline_service
from app.services.timeline_service import CORRELATION_LABELS
from app.services import audit_service
from app.schemas.common import MAX_OFFSET

router = APIRouter(prefix="/investigations/{investigation_id}", tags=["Evidence and correlations"])

Pipeline = Annotated[EmbeddingPipeline, Depends(get_embedding_pipeline)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=MAX_OFFSET)]

_SUBJECT_TYPES = {
    "input_id": "USERNAME_INPUT",
    "profile_id": "PROFILE",
    "image_id": "IMAGE",
    "face_id": "FACE",
    "similarity_result_id": "SIMILARITY_RESULT",
}


def _evidence(evidence: Evidence, source_name: str | None) -> EvidenceResponse:
    column, subject_id = evidence.subject
    return EvidenceResponse(
        id=evidence.id,
        investigation_id=evidence.investigation_id,
        evidence_type=evidence.evidence_type,
        status=evidence.status,
        reviewed_at=evidence.reviewed_at,
        subject=SubjectRef(type=_SUBJECT_TYPES[column], id=subject_id),  # type: ignore[arg-type]
        title=evidence.title,
        description=evidence.description,
        url=evidence.url,
        sha256=evidence.sha256,
        source=SourceInfo(id=evidence.source_id, name=source_name) if evidence.source_id and source_name else None,
        details=dict(evidence.details or {}),
        observed_at=evidence.observed_at,
        created_at=evidence.created_at,
        updated_at=evidence.updated_at,
    )


def _ref(evidence: Evidence) -> EvidenceRef:
    return EvidenceRef(id=evidence.id, evidence_type=evidence.evidence_type, title=evidence.title, url=evidence.url, status=evidence.status)


def _correlation(item: Correlation, a: Evidence, b: Evidence) -> CorrelationResponse:
    return CorrelationResponse(
        id=item.id,
        investigation_id=item.investigation_id,
        correlation_type=item.correlation_type,
        directed=item.correlation_type not in SYMMETRIC_TYPES,
        evidence_a=_ref(a),
        evidence_b=_ref(b),
        strength=item.strength,
        explanation=item.explanation,
        details=dict(item.details or {}),
        status=item.status,
        reviewed_at=item.reviewed_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.post("/correlations/process", response_model=CorrelationRunResponse)
def process_correlations(investigation_id: int, user: CurrentUser, db: DbSession, pipeline: Pipeline) -> CorrelationRunResponse:
    """Generate evidence from the investigation's existing records, then apply the deterministic
    correlation rules. Repeatable; never duplicates; review decisions are kept. No external requests.
    409 if the investigation is completed/archived or a run is already in progress."""
    run = correlation_service.process(db, user, investigation_id, pipeline.info)
    timeline_service.record_activity(db, investigation_id)
    return CorrelationRunResponse(**asdict(run))


@router.get("/evidence", response_model=EvidenceListResponse)
def list_evidence(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    evidence_type: EvidenceType | None = None,
    status: ReviewStatus | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> EvidenceListResponse:
    rows, total = evidence_service.list_evidence(db, user, investigation_id, limit, offset, evidence_type, status)
    return EvidenceListResponse(items=[_evidence(*row) for row in rows], total=total, limit=limit, offset=offset)


@router.get("/evidence/{evidence_id}", response_model=EvidenceResponse)
def get_evidence(investigation_id: int, evidence_id: int, user: CurrentUser, db: DbSession) -> EvidenceResponse:
    return _evidence(*evidence_service.get_evidence(db, user, investigation_id, evidence_id))


@router.patch("/evidence/{evidence_id}", response_model=EvidenceResponse)
def review_evidence(investigation_id: int, evidence_id: int, request: ReviewRequest, user: CurrentUser, db: DbSession, http: Request) -> EvidenceResponse:
    """Set the review status (the only editable field). ACCEPTED is not proof of identity."""
    evidence, source = evidence_service.review_evidence(db, user, investigation_id, evidence_id, request.status)
    timeline_service.record_review(db, evidence, "evidence", evidence.title)
    audit_service.note(http, status=request.status.value)
    return _evidence(evidence, source)


@router.get("/correlations", response_model=CorrelationListResponse)
def list_correlations(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    correlation_type: CorrelationType | None = None,
    status: ReviewStatus | None = None,
    evidence_id: int | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> CorrelationListResponse:
    """Correlations, strongest first. Each is a potential relationship requiring human verification."""
    rows, total = correlation_service.list_correlations(db, user, investigation_id, limit, offset, correlation_type, status, evidence_id)
    return CorrelationListResponse(items=[_correlation(*row) for row in rows], total=total, limit=limit, offset=offset)


@router.get("/correlations/{correlation_id}", response_model=CorrelationResponse)
def get_correlation(investigation_id: int, correlation_id: int, user: CurrentUser, db: DbSession) -> CorrelationResponse:
    return _correlation(*correlation_service.get_correlation(db, user, investigation_id, correlation_id))


@router.patch("/correlations/{correlation_id}", response_model=CorrelationResponse)
def review_correlation(
    investigation_id: int, correlation_id: int, request: ReviewRequest, user: CurrentUser, db: DbSession, http: Request
) -> CorrelationResponse:
    """Set the review status (the only editable field). ACCEPTED is not proof of identity."""
    item, a, b = correlation_service.review_correlation(db, user, investigation_id, correlation_id, request.status)
    timeline_service.record_review(db, item, "correlation", f"{CORRELATION_LABELS[item.correlation_type]} correlation")
    audit_service.note(http, status=request.status.value)
    return _correlation(item, a, b)
