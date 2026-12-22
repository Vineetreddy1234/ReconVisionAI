from fastapi import APIRouter, Request, Response, status

from app.core.dependencies import CurrentUser, DbSession
from app.schemas.investigation import InputCreate, InputResponse
from app.services import audit_service, input_service
from app.services import timeline_service

router = APIRouter(prefix="/investigations/{investigation_id}/inputs", tags=["Inputs"])


@router.post("", response_model=InputResponse, status_code=status.HTTP_201_CREATED)
def add_input(investigation_id: int, data: InputCreate, user: CurrentUser, db: DbSession, http: Request) -> InputResponse:
    """Add a username (validated, stored lower-case, status PENDING). Duplicates are rejected with 409."""
    created = input_service.create_username_input(db, user, investigation_id, data.input_value)
    audit_service.note(http, resource_id=created.id)
    timeline_service.record_activity(db, investigation_id)
    return InputResponse.model_validate(created)


@router.get("", response_model=list[InputResponse])
def list_inputs(investigation_id: int, user: CurrentUser, db: DbSession) -> list[InputResponse]:
    return [InputResponse.model_validate(item) for item in input_service.list_inputs(db, user, investigation_id)]


@router.delete("/{input_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_input(investigation_id: int, input_id: int, user: CurrentUser, db: DbSession) -> Response:
    input_service.delete_input(db, user, investigation_id, input_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
