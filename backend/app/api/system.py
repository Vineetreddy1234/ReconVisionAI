from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import check_database_connection, check_schema_loaded, get_db
from app.schemas.system import AppInfo, HealthStatus

router = APIRouter(tags=["system"])


@router.get("/", response_model=AppInfo)
def read_root() -> AppInfo:
    settings = get_settings()
    return AppInfo(name=settings.app_name, version=settings.app_version, status="running")


@router.get("/health", response_model=HealthStatus, response_model_by_alias=True)
def read_health(response: Response, db: Session = Depends(get_db)) -> HealthStatus:
    if not check_database_connection(db):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthStatus(status="unhealthy", database="unavailable", schema_="unknown")
    schema = "loaded" if check_schema_loaded(db) else "not_migrated"
    return HealthStatus(status="healthy", database="connected", schema_=schema)
