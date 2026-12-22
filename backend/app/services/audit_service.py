"""Audit trail: one place that decides what is recorded, and how.

Recording is driven by AUDITED_ROUTES (method + route template -> action) and done by `audit_middleware`
after the response is known, so routes do not insert rows themselves and failures are captured too:
2xx -> SUCCESS; 401/403/404/429 -> DENIED; any other error -> FAILED. A route may add a resource id or a
few safe details with `note()`. A presented-but-invalid token is recorded as TOKEN_EXPIRED / TOKEN_FAILURE.

Write policy: the record is written in its own session after the business transaction has finished, so it
can never corrupt it. If the audit write itself fails, the error is logged (ids only) and the response is
returned unchanged (fail-open), so an audit problem cannot take the application down.
Plain GET requests are not recorded, except the views listed below (graph, timeline, profile, report download).
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.db.database import get_db
from app.models import AuditAction, AuditLog, AuditResult, Investigation, User
from app.services.investigation_service import get_owned_investigation

logger = logging.getLogger("app.audit")

A = AuditAction
INV = "/investigations/{investigation_id}"  # route templates, without the API prefix


@dataclass(frozen=True)
class Audited:
    success: AuditAction | None  # None: successes are not recorded (e.g. a sign-up code being sent)
    failure: AuditAction
    resource_type: str | None = None
    resource_param: str | None = None  # path parameter holding the resource id


def _same(action: AuditAction, resource_type: str | None = None, resource_param: str | None = None) -> Audited:
    return Audited(action, action, resource_type, resource_param)


AUDITED_ROUTES: dict[tuple[str, str], Audited] = {
    ("POST", "/auth/login"): Audited(A.LOGIN_SUCCESS, A.LOGIN_FAILURE, "user"),
    ("POST", "/auth/register"): Audited(A.REGISTRATION_SUCCESS, A.REGISTRATION_FAILURE, "user"),
    ("POST", "/auth/register/send-code"): Audited(None, A.REGISTRATION_FAILURE),
    ("POST", "/auth/register/verify-code"): Audited(None, A.REGISTRATION_FAILURE),
    ("POST", "/auth/password/reset"): _same(A.PASSWORD_RESET),
    ("POST", "/auth/me/password"): _same(A.PASSWORD_CHANGED, "user"),
    ("POST", "/auth/me/email"): _same(A.EMAIL_CHANGED, "user"),
    ("DELETE", "/auth/me"): _same(A.ACCOUNT_DELETED, "user"),
    ("POST", "/investigations"): _same(A.INVESTIGATION_CREATED, "investigation"),
    ("PATCH", INV): _same(A.INVESTIGATION_UPDATED, "investigation"),
    ("DELETE", INV): _same(A.INVESTIGATION_DELETED, "investigation"),
    ("POST", f"{INV}/inputs"): _same(A.USERNAME_ADDED, "input"),
    ("DELETE", f"{INV}/inputs/{{input_id}}"): _same(A.USERNAME_REMOVED, "input", "input_id"),
    ("POST", f"{INV}/process"): _same(A.INPUT_PROCESSED),
    ("POST", f"{INV}/discover"): Audited(A.DISCOVERY_COMPLETED, A.DISCOVERY_FAILED),
    ("GET", f"{INV}/profiles/{{profile_id}}"): _same(A.PROFILE_VIEWED, "profile", "profile_id"),
    ("POST", f"{INV}/images"): _same(A.IMAGE_UPLOADED, "image"),
    ("DELETE", f"{INV}/images/{{image_id}}"): _same(A.IMAGE_DELETED, "image", "image_id"),
    ("POST", f"{INV}/embeddings/process"): _same(A.EMBEDDING_PROCESSING_COMPLETED),
    ("POST", f"{INV}/faces/{{face_id}}/similarity"): _same(A.SIMILARITY_SEARCH_COMPLETED, "face", "face_id"),
    ("POST", f"{INV}/correlations/process"): _same(A.CORRELATIONS_PROCESSED),
    ("PATCH", f"{INV}/evidence/{{evidence_id}}"): _same(A.EVIDENCE_REVIEWED, "evidence", "evidence_id"),
    ("PATCH", f"{INV}/correlations/{{correlation_id}}"): _same(A.CORRELATION_REVIEWED, "correlation", "correlation_id"),
    ("POST", f"{INV}/timeline/sync"): _same(A.TIMELINE_SYNCED),
    ("GET", f"{INV}/graph"): _same(A.GRAPH_VIEWED),
    ("GET", f"{INV}/timeline"): _same(A.TIMELINE_VIEWED),
    ("POST", f"{INV}/reports"): _same(A.REPORT_CREATED, "report"),
    ("GET", f"{INV}/reports/{{report_id}}/download"): _same(A.REPORT_DOWNLOADED, "report", "report_id"),
    ("DELETE", f"{INV}/reports/{{report_id}}"): _same(A.REPORT_DELETED, "report", "report_id"),
}

# Filter categories for the audit API/UI -> actions.
CATEGORIES: dict[str, tuple[AuditAction, ...]] = {
    "authentication": (A.LOGIN_SUCCESS, A.LOGIN_FAILURE, A.TOKEN_FAILURE, A.TOKEN_EXPIRED, A.REGISTRATION_SUCCESS,
                       A.REGISTRATION_FAILURE, A.PASSWORD_CHANGED, A.PASSWORD_RESET, A.EMAIL_CHANGED, A.ACCOUNT_DELETED),
    "investigation": (A.INVESTIGATION_CREATED, A.INVESTIGATION_UPDATED, A.INVESTIGATION_STATUS_CHANGED, A.INVESTIGATION_DELETED,
                      A.USERNAME_ADDED, A.USERNAME_REMOVED, A.INPUT_PROCESSED, A.TIMELINE_SYNCED, A.GRAPH_VIEWED, A.TIMELINE_VIEWED),
    "osint": (A.DISCOVERY_COMPLETED, A.DISCOVERY_FAILED, A.PROFILE_VIEWED),
    "images": (A.IMAGE_UPLOADED, A.IMAGE_DELETED),
    "vision": (A.EMBEDDING_PROCESSING_COMPLETED, A.SIMILARITY_SEARCH_COMPLETED),
    "evidence": (A.CORRELATIONS_PROCESSED, A.EVIDENCE_REVIEWED),
    "correlation": (A.CORRELATIONS_PROCESSED, A.CORRELATION_REVIEWED),
    "reports": (A.REPORT_CREATED, A.REPORT_DOWNLOADED, A.REPORT_DELETED),
}  # fmt: skip

SAFE_DETAIL_KEYS = frozenset({"format", "status", "count", "faces", "image_status", "created", "existing", "reason",
                              "evidence_total", "correlations_total", "correlations_created", "results", "step"})  # fmt: skip
INT64_MAX = 2**63 - 1


def note(request: Request, *, resource_id: int | None = None, user_id: int | None = None,
         action: AuditAction | None = None, result: AuditResult | None = None, **details: Any) -> None:  # fmt: skip
    """Let a route add what only it knows (a new resource's id, a status, a count) to its audit record.
    `result` overrides the status-derived result, e.g. FAILED for a report whose generation failed (still 201)."""
    current = getattr(request.state, "audit", {})
    fields = {"resource_id": resource_id, "user_id": user_id, "action": action, "result": result}
    current.update({k: v for k, v in fields.items() if v is not None})
    current.setdefault("details", {}).update(details)
    request.state.audit = current


def _result(status_code: int) -> AuditResult:
    if status_code < 400:
        return AuditResult.SUCCESS
    if status_code in (401, 403, 404, 429):
        return AuditResult.DENIED
    return AuditResult.FAILED


def _small_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= INT64_MAX else None


def build_record(request: Request, status_code: int) -> AuditLog | None:
    """The record for this finished request, or None if it is not audited."""
    state = request.state
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    prefix = get_settings().api_prefix
    if path and path.startswith(prefix + "/"):
        path = path[len(prefix):]
    audited = AUDITED_ROUTES.get((request.method, path)) if path else None
    token_problem = getattr(state, "audit_token", None)
    noted: dict[str, Any] = getattr(state, "audit", {})
    result = noted.get("result") or _result(status_code)
    params = request.scope.get("path_params", {})

    if status_code == 401 and token_problem:  # a presented token was rejected (missing tokens are not recorded)
        action = A.TOKEN_EXPIRED if token_problem == "expired" else A.TOKEN_FAILURE
        resource_type, resource_id = None, None
    elif audited is None:
        return None
    else:
        action = noted.get("action") or (audited.success if _result(status_code) is AuditResult.SUCCESS else audited.failure)
        if action is None:
            return None
        resource_type = audited.resource_type
        resource_id = noted.get("resource_id") or (_small_int(params.get(audited.resource_param)) if audited.resource_param else None)
        if resource_type == "investigation" and resource_id is None:
            resource_id = _small_int(params.get("investigation_id"))

    details = {k: v for k, v in noted.get("details", {}).items() if k in SAFE_DETAIL_KEYS and v is not None}
    if status_code >= 400:
        details["status_code"] = status_code
    return AuditLog(
        user_id=noted.get("user_id") or getattr(state, "audit_user_id", None),
        investigation_id=_small_int(params.get("investigation_id")) or (_small_int(resource_id) if resource_type == "investigation" else None),
        action=action,
        result=result,
        resource_type=resource_type,
        resource_id=_small_int(resource_id),
        ip_address=(request.client.host if request.client else None),
        user_agent=(request.headers.get("user-agent") or "")[:300] or None,
        details=details or None,
    )


def write(app_overrides: dict, record: AuditLog) -> None:
    """Persist one record in its own session (honours the get_db dependency override used by tests)."""
    sessions = app_overrides.get(get_db, get_db)()
    db: Session = next(sessions)
    try:
        db.add(record)
        db.commit()
    except Exception:  # noqa: BLE001 - fail-open by policy; never let auditing break the request
        db.rollback()
        logger.error("audit_write_failed action=%s result=%s", record.action, record.result)
    finally:
        sessions.close()


async def audit_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    try:
        record = build_record(request, response.status_code)
    except Exception:  # noqa: BLE001 - see write()
        logger.error("audit_build_failed method=%s", request.method)
        return response
    if record is not None:
        await run_in_threadpool(write, request.app.dependency_overrides, record)
    return response


# --- Read access (owner only) ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuditEntry:
    record: AuditLog
    actor: str  # "you", "another account" or "unauthenticated": never another user's id


def list_for_investigation(
    db: Session, owner: User, investigation_id: int, page: int, page_size: int,
    result: AuditResult | None = None, category: str | None = None,
    since: datetime | None = None, until: datetime | None = None,
) -> tuple[Investigation, list[AuditEntry], int]:  # fmt: skip
    """This investigation's records, newest first (ties by id). Records from before it existed (e.g. probes of
    an id that was later reused) are excluded."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    created = investigation.created_at.replace(tzinfo=None)
    query = select(AuditLog).where(AuditLog.investigation_id == investigation.id, AuditLog.occurred_at >= created)
    if result is not None:
        query = query.where(AuditLog.result == result)
    if category is not None:
        query = query.where(AuditLog.action.in_(CATEGORIES[category]))
    if since is not None:
        query = query.where(AuditLog.occurred_at >= _naive(since))
    if until is not None:
        query = query.where(AuditLog.occurred_at <= _naive(until))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(page_size).offset((page - 1) * page_size))
    entries = [
        AuditEntry(r, "you" if r.user_id == owner.id else "unauthenticated" if r.user_id is None else "another account") for r in rows
    ]
    return investigation, entries, total


def _naive(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
