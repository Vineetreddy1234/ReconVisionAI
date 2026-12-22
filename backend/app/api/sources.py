from fastapi import APIRouter
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.models import Source
from app.schemas.source import SourceResponse

router = APIRouter(prefix="/sources", tags=["Sources"])


@router.get("", response_model=list[SourceResponse])
def list_sources(_user: CurrentUser, db: DbSession) -> list[SourceResponse]:
    """Active OSINT sources (reference data from `python -m app.db.seed`)."""
    sources = db.scalars(select(Source).where(Source.is_active.is_(True)).order_by(Source.name))
    return [SourceResponse.model_validate(source) for source in sources]
