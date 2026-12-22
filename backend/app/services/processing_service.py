"""Prepares an investigation's inputs for OSINT discovery. No external source is contacted here:
processing marks validated inputs READY so the Phase 5 engine can consume them."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models import InputStatus, InputType, Investigation, InvestigationInput, InvestigationStatus, User
from app.services.errors import ConflictError
from app.services.investigation_service import get_owned_investigation

ProcessingStatus = Literal["NO_INPUTS", "PENDING", "READY"]


@dataclass(frozen=True)
class InputCounts:
    total: int
    usernames: int
    pending: int
    ready: int
    failed: int

    @property
    def processing_status(self) -> ProcessingStatus:
        if self.total == 0:
            return "NO_INPUTS"
        return "PENDING" if self.pending else "READY"


@dataclass(frozen=True)
class ProcessingResult:
    investigation: Investigation
    processed: int
    processed_at: datetime | None
    counts: InputCounts


def count_inputs(db: Session, investigation_id: int) -> InputCounts:
    """One grouped query over the investigation's inputs."""
    rows = db.execute(
        select(InvestigationInput.input_type, InvestigationInput.status, func.count())
        .where(InvestigationInput.investigation_id == investigation_id)
        .group_by(InvestigationInput.input_type, InvestigationInput.status)
    ).all()
    return InputCounts(
        total=sum(count for _, _, count in rows),
        usernames=sum(count for input_type, _, count in rows if input_type is InputType.USERNAME),
        pending=sum(count for _, status, count in rows if status is InputStatus.PENDING),
        ready=sum(count for _, status, count in rows if status is InputStatus.READY),
        failed=sum(count for _, status, count in rows if status is InputStatus.FAILED),
    )


def get_summary(db: Session, owner: User, investigation_id: int) -> tuple[Investigation, InputCounts]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    return investigation, count_inputs(db, investigation.id)


def process_investigation(db: Session, owner: User, investigation_id: int) -> ProcessingResult:
    """Mark every PENDING input READY and move a DRAFT investigation to ACTIVE. Idempotent."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    if investigation.status in (InvestigationStatus.COMPLETED, InvestigationStatus.ARCHIVED):
        raise ConflictError(f"A {investigation.status.value.lower()} investigation cannot be processed; set it to ACTIVE first")
    if count_inputs(db, investigation.id).total == 0:
        raise ConflictError("Add at least one username before processing")

    # Inputs were validated and normalized when added, so processing cannot fail here.
    now = utc_now()
    processed = db.execute(
        update(InvestigationInput)
        .where(
            InvestigationInput.investigation_id == investigation.id,
            InvestigationInput.status == InputStatus.PENDING,
        )
        .values(status=InputStatus.READY, processed_at=now)
    ).rowcount
    if investigation.status is InvestigationStatus.DRAFT:
        investigation.status = InvestigationStatus.ACTIVE
    if processed:
        investigation.updated_at = now
    db.commit()
    return ProcessingResult(
        investigation=investigation,
        processed=processed,
        processed_at=now if processed else None,
        counts=count_inputs(db, investigation.id),
    )
