from fastapi import APIRouter

from app.core.dependencies import CurrentUser, DbSession
from app.schemas.dashboard import DashboardResponse
from app.services import dashboard_service

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(user: CurrentUser, db: DbSession) -> DashboardResponse:
    """Totals across the signed-in user's investigations, plus the 5 most recently updated ones."""
    return dashboard_service.overview(db, user)
