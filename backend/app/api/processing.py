from fastapi import APIRouter

from app.core.dependencies import CurrentUser, DbSession
from app.schemas.investigation import ProcessingResponse
from app.services import processing_service
from app.services import timeline_service

router = APIRouter(prefix="/investigations/{investigation_id}", tags=["Processing"])


@router.post("/process", response_model=ProcessingResponse)
def process_investigation(investigation_id: int, user: CurrentUser, db: DbSession) -> ProcessingResponse:
    """Mark the investigation's PENDING inputs READY for OSINT discovery and move a DRAFT investigation
    to ACTIVE. Contacts no external source. Safe to repeat: already-READY inputs are left as they are."""
    result = processing_service.process_investigation(db, user, investigation_id)
    timeline_service.record_activity(db, investigation_id)
    return ProcessingResponse(
        investigation_id=result.investigation.id,
        investigation_status=result.investigation.status,
        status="READY",
        processed_inputs=result.processed,
        total_inputs=result.counts.total,
        ready_inputs=result.counts.ready,
        processed_at=result.processed_at,
    )
