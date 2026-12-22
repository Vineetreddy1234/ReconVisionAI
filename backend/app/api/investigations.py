from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.core.dependencies import CurrentUser, DbSession
from app.schemas.investigation import (
    InvestigationCreate,
    InvestigationListResponse,
    InvestigationResponse,
    InvestigationSummary,
    InvestigationUpdate,
)
from app.services import investigation_service as service
from app.services import processing_service
from app.services import timeline_service
from app.models import AuditAction
from app.services import audit_service
from app.schemas.common import MAX_OFFSET

router = APIRouter(prefix="/investigations", tags=["Investigations"])


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def create_investigation(data: InvestigationCreate, user: CurrentUser, db: DbSession, http: Request) -> InvestigationResponse:
    """Create an investigation owned by the caller. Starts as DRAFT."""
    investigation = service.create_investigation(db, user, data)
    audit_service.note(http, resource_id=investigation.id)
    timeline_service.record_activity(db, investigation.id)
    return InvestigationResponse.model_validate(investigation)


@router.get("", response_model=InvestigationListResponse)
def list_investigations(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> InvestigationListResponse:
    """The caller's investigations, most recently updated first."""
    items, total = service.list_investigations(db, user, limit, offset)
    return InvestigationListResponse(
        items=[InvestigationResponse.model_validate(item) for item in items], total=total, limit=limit, offset=offset
    )


@router.get("/{investigation_id}", response_model=InvestigationResponse)
def get_investigation(investigation_id: int, user: CurrentUser, db: DbSession) -> InvestigationResponse:
    return InvestigationResponse.model_validate(service.get_owned_investigation(db, user, investigation_id))


@router.get("/{investigation_id}/summary", response_model=InvestigationSummary)
def get_investigation_summary(investigation_id: int, user: CurrentUser, db: DbSession) -> InvestigationSummary:
    """Input counts and processing state, from one grouped query."""
    investigation, counts = processing_service.get_summary(db, user, investigation_id)
    return InvestigationSummary(
        id=investigation.id,
        name=investigation.name,
        status=investigation.status,
        total_inputs=counts.total,
        username_inputs=counts.usernames,
        pending_inputs=counts.pending,
        ready_inputs=counts.ready,
        failed_inputs=counts.failed,
        processing_status=counts.processing_status,
    )


@router.patch("/{investigation_id}", response_model=InvestigationResponse)
def update_investigation(
    investigation_id: int, data: InvestigationUpdate, user: CurrentUser, db: DbSession, http: Request
) -> InvestigationResponse:
    before = service.get_owned_investigation(db, user, investigation_id).status
    updated = service.update_investigation(db, user, investigation_id, data)
    if updated.status != before:
        audit_service.note(http, action=AuditAction.INVESTIGATION_STATUS_CHANGED, status=updated.status.value)
    return InvestigationResponse.model_validate(updated)


@router.delete("/{investigation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_investigation(investigation_id: int, user: CurrentUser, db: DbSession) -> Response:
    """Permanently delete the investigation and all data that belongs to it."""
    service.delete_investigation(db, user, investigation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
