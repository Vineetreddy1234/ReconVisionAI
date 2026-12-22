from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import CurrentUser
from app.core.rate_limit import per_user
from app.osint.engine import OsintEngine, get_osint_engine
from app.schemas.universal_search import (
    PlatformCatalogResponse,
    UniversalSearchRequest,
    UniversalSearchResponse,
)
from app.services import universal_search_service

router = APIRouter(tags=["Universal Search"])

Engine = Annotated[OsintEngine, Depends(get_osint_engine)]


@router.get("/platforms", response_model=PlatformCatalogResponse)
def list_platforms(_user: CurrentUser) -> PlatformCatalogResponse:
    """List every registered OSINT platform connector, its discovery mode, and whether it is configured."""
    items = universal_search_service.list_platform_catalog()
    return PlatformCatalogResponse(items=items, total=len(items))


@router.post(
    "/universal-search",
    response_model=UniversalSearchResponse,
    dependencies=[per_user("universal_search", "discoveries_per_minute", 60)],
)
def universal_search(
    payload: UniversalSearchRequest,
    _user: CurrentUser,
    engine: Engine,
) -> UniversalSearchResponse:
    """Run a single username across all configured platforms in parallel and return deduplicated public results."""
    return universal_search_service.run_universal_search(payload.username, engine, payload.connectors)
