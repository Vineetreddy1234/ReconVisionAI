from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Face, Image, InputType, Investigation, InvestigationInput, InvestigationStatus, Profile, User
from app.schemas.dashboard import DashboardResponse
from app.schemas.investigation import InvestigationResponse

RECENT_LIMIT = 5


def overview(db: Session, owner: User) -> DashboardResponse:
    """Totals across the owner's investigations, plus the most recently updated ones."""
    owned = select(Investigation.id).where(Investigation.owner_id == owner.id).scalar_subquery()

    def count(statement: Select) -> int:
        return db.scalar(statement) or 0

    by_status = dict.fromkeys(InvestigationStatus, 0)
    rows = db.execute(
        select(Investigation.status, func.count()).where(Investigation.owner_id == owner.id).group_by(Investigation.status)
    )
    for status, n in rows:
        by_status[status] = n

    recent = db.scalars(
        select(Investigation)
        .where(Investigation.owner_id == owner.id)
        .order_by(Investigation.updated_at.desc(), Investigation.id.desc())
        .limit(RECENT_LIMIT)
    )
    return DashboardResponse(
        investigations=sum(by_status.values()),
        by_status=by_status,
        usernames=count(
            select(func.count())
            .select_from(InvestigationInput)
            .where(InvestigationInput.investigation_id.in_(owned), InvestigationInput.input_type == InputType.USERNAME)
        ),
        profiles_found=count(select(func.count()).select_from(Profile).where(Profile.investigation_id.in_(owned))),
        images=count(select(func.count()).select_from(Image).where(Image.investigation_id.in_(owned))),
        faces=count(select(func.count()).select_from(Face).join(Image).where(Image.investigation_id.in_(owned))),
        recent=[InvestigationResponse.model_validate(item) for item in recent],
    )
