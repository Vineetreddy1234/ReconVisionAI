from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DDL, JSON, DateTime, Index, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_column, utc_now


class AuditAction(StrEnum):
    # Authentication and account
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILURE = "LOGIN_FAILURE"
    TOKEN_FAILURE = "TOKEN_FAILURE"  # a presented token was invalid (bad signature, malformed, wrong type)
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    REGISTRATION_SUCCESS = "REGISTRATION_SUCCESS"
    REGISTRATION_FAILURE = "REGISTRATION_FAILURE"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    PASSWORD_RESET = "PASSWORD_RESET"
    EMAIL_CHANGED = "EMAIL_CHANGED"
    ACCOUNT_DELETED = "ACCOUNT_DELETED"
    # Investigation
    INVESTIGATION_CREATED = "INVESTIGATION_CREATED"
    INVESTIGATION_UPDATED = "INVESTIGATION_UPDATED"
    INVESTIGATION_STATUS_CHANGED = "INVESTIGATION_STATUS_CHANGED"
    INVESTIGATION_DELETED = "INVESTIGATION_DELETED"
    # Inputs and OSINT
    USERNAME_ADDED = "USERNAME_ADDED"
    USERNAME_REMOVED = "USERNAME_REMOVED"
    INPUT_PROCESSED = "INPUT_PROCESSED"
    DISCOVERY_COMPLETED = "DISCOVERY_COMPLETED"
    DISCOVERY_FAILED = "DISCOVERY_FAILED"
    PROFILE_VIEWED = "PROFILE_VIEWED"
    # Images and vision
    IMAGE_UPLOADED = "IMAGE_UPLOADED"  # includes the face detection run during upload
    IMAGE_DELETED = "IMAGE_DELETED"
    EMBEDDING_PROCESSING_COMPLETED = "EMBEDDING_PROCESSING_COMPLETED"
    SIMILARITY_SEARCH_COMPLETED = "SIMILARITY_SEARCH_COMPLETED"
    # Evidence, correlations, graph, timeline
    CORRELATIONS_PROCESSED = "CORRELATIONS_PROCESSED"  # evidence rebuilt + correlation rules applied
    EVIDENCE_REVIEWED = "EVIDENCE_REVIEWED"
    CORRELATION_REVIEWED = "CORRELATION_REVIEWED"
    TIMELINE_SYNCED = "TIMELINE_SYNCED"
    GRAPH_VIEWED = "GRAPH_VIEWED"
    TIMELINE_VIEWED = "TIMELINE_VIEWED"
    # Reports
    REPORT_CREATED = "REPORT_CREATED"
    REPORT_DOWNLOADED = "REPORT_DOWNLOADED"
    REPORT_DELETED = "REPORT_DELETED"


class AuditResult(StrEnum):
    SUCCESS = "SUCCESS"
    DENIED = "DENIED"  # not authenticated, not allowed / not found, or rate limited
    FAILED = "FAILED"  # rejected or failed for another reason (validation, conflict, server error)


class AuditLog(Base):
    """Append-only security/accountability record: which application action happened, by whom, with what result.

    Not the investigation timeline (that is `timeline_events`). `user_id` and `investigation_id` are plain
    integers on purpose (no foreign keys): records outlive deleted accounts and investigations, keeping only
    ids and small, safe details (never request bodies, tokens, passwords, file paths, vectors or contents).
    Triggers make the table append-only at the database level.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_investigation_time", "investigation_id", "occurred_at", "id"),
        Index("ix_audit_logs_user_time", "user_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    user_id: Mapped[int | None] = mapped_column(Integer)
    investigation_id: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[AuditAction] = mapped_column(enum_column(AuditAction, "audit_action"))
    result: Mapped[AuditResult] = mapped_column(enum_column(AuditResult, "audit_result"))
    resource_type: Mapped[str | None] = mapped_column(String(40))
    resource_id: Mapped[int | None] = mapped_column(Integer)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)


APPEND_ONLY_TRIGGERS = (
    "CREATE TRIGGER IF NOT EXISTS audit_logs_no_update BEFORE UPDATE ON audit_logs "
    "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS audit_logs_no_delete BEFORE DELETE ON audit_logs "
    "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
)
for statement in APPEND_ONLY_TRIGGERS:  # also created by create_all (tests), not only by the migration
    event.listen(AuditLog.__table__, "after_create", DDL(statement).execute_if(dialect="sqlite"))
