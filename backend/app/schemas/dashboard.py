from pydantic import BaseModel

from app.models import InvestigationStatus
from app.schemas.investigation import InvestigationResponse


class DashboardResponse(BaseModel):
    investigations: int
    by_status: dict[InvestigationStatus, int]
    usernames: int
    profiles_found: int
    images: int
    faces: int
    recent: list[InvestigationResponse]
