from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.core.dependencies import CurrentUser, DbSession
from app.models import AuditAction, AuditResult
from app.schemas.common import MAX_PAGE, UtcDatetime
from app.services import audit_service

router = APIRouter(prefix="/investigations/{investigation_id}/audit-logs", tags=["Audit"])

Category = Literal["authentication", "investigation", "osint", "images", "vision", "evidence", "correlation", "reports"]


class AuditEntryResponse(BaseModel):
    id: int
    occurred_at: UtcDatetime
    action: AuditAction
    result: AuditResult
    resource_type: str | None
    resource_id: int | None
    actor: Literal["you", "another account", "unauthenticated"]
    details: dict[str, Any]


class AuditListResponse(BaseModel):
    items: list[AuditEntryResponse]
    total: int
    page: int
    page_size: int


@router.get("", response_model=AuditListResponse)
def list_audit_logs(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    result: AuditResult | None = None,
    category: Category | None = None,
    since: Annotated[datetime | None, Query(alias="from")] = None,
    until: Annotated[datetime | None, Query(alias="to")] = None,
) -> AuditListResponse:
    """This investigation's audit trail, newest first (owner only, read-only; there is no write endpoint).
    Other accounts appear only as "another account"; IP addresses and user agents are not returned."""
    _, entries, total = audit_service.list_for_investigation(db, user, investigation_id, page, page_size, result, category, since, until)
    return AuditListResponse(
        items=[
            AuditEntryResponse(
                id=e.record.id, occurred_at=e.record.occurred_at, action=e.record.action, result=e.record.result,
                resource_type=e.record.resource_type, resource_id=e.record.resource_id,
                actor=e.actor,  # type: ignore[arg-type]
                details=dict(e.record.details or {}),
            )
            for e in entries
        ],  # fmt: skip
        total=total,
        page=page,
        page_size=page_size,
    )
