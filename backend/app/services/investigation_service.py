"""Investigation operations. Every query is scoped to the owner: callers pass the
authenticated user, and another user's investigation is indistinguishable from a missing one."""

from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.cv.storage import get_image_storage
from app.models import Image, Investigation, InvestigationStatus, Report, User
from app.services.errors import NotFoundError

if TYPE_CHECKING:  # type hints only: the schemas import the input service, which imports this module
    from app.schemas.investigation import InvestigationCreate, InvestigationUpdate

INVESTIGATION_NOT_FOUND = "Investigation not found"


def create_investigation(db: Session, owner: User, data: "InvestigationCreate") -> Investigation:
    investigation = Investigation(owner_id=owner.id, name=data.name, description=data.description)
    db.add(investigation)
    db.commit()
    return investigation


def list_investigations(db: Session, owner: User, limit: int, offset: int) -> tuple[list[Investigation], int]:
    owned = Investigation.owner_id == owner.id
    total = db.scalar(select(func.count()).select_from(Investigation).where(owned)) or 0
    items = db.scalars(
        select(Investigation)
        .where(owned)
        .order_by(Investigation.updated_at.desc(), Investigation.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def get_owned_investigation(db: Session, owner: User, investigation_id: int) -> Investigation:
    investigation = db.scalar(
        select(Investigation).where(Investigation.id == investigation_id, Investigation.owner_id == owner.id)
    )
    if investigation is None:
        raise NotFoundError(INVESTIGATION_NOT_FOUND)
    return investigation


def update_investigation(db: Session, owner: User, investigation_id: int, data: "InvestigationUpdate") -> Investigation:
    investigation = get_owned_investigation(db, owner, investigation_id)
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(investigation, field, value)
    if "status" in changes:
        _sync_completed_at(investigation)
    db.commit()
    return investigation


def _sync_completed_at(investigation: Investigation) -> None:
    if investigation.status is InvestigationStatus.COMPLETED and investigation.completed_at is None:
        investigation.completed_at = utc_now()
    elif investigation.status in (InvestigationStatus.DRAFT, InvestigationStatus.ACTIVE):
        investigation.completed_at = None


def delete_investigation(db: Session, owner: User, investigation_id: int) -> None:
    investigation = get_owned_investigation(db, owner, investigation_id)
    image_paths = list(db.scalars(select(Image.file_path).where(Image.investigation_id == investigation.id)))
    report_paths = db.scalars(select(Report.file_path).where(Report.investigation_id == investigation.id, Report.file_path.is_not(None)))
    paths = [*image_paths, *report_paths]
    db.delete(investigation)  # schema cascades remove its data rows
    db.commit()
    storage = get_image_storage()
    for path in paths:  # stored files (images and generated reports) go too, after the commit succeeded
        storage.delete(path)
