from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from app.models import InputStatus, InputType, InvestigationStatus
from app.schemas.common import UtcDatetime
from app.services.input_service import InvalidUsernameError, normalize_username

InvestigationName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


def _username(value: str) -> str:
    try:
        return normalize_username(value)
    except InvalidUsernameError as exc:
        # Custom error type keeps the message clean ("Username may only contain ...").
        raise PydanticCustomError("username_invalid", str(exc)) from None


# Validated and normalized by the input service's rules; the raw length bound only limits work done.
Username = Annotated[str, Field(max_length=500), AfterValidator(_username)]


class InvestigationCreate(BaseModel):
    # extra="forbid": clients cannot smuggle in owner_id, status, timestamps, ...
    model_config = ConfigDict(extra="forbid")

    name: InvestigationName
    description: Description | None = None


class InvestigationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: InvestigationName | None = None
    description: Description | None = None  # explicit null clears it
    status: InvestigationStatus | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> "InvestigationUpdate":
        for field in ("name", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    status: InvestigationStatus
    created_at: UtcDatetime
    updated_at: UtcDatetime
    completed_at: UtcDatetime | None


class InvestigationListResponse(BaseModel):
    items: list[InvestigationResponse]
    total: int
    limit: int
    offset: int


class InputCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Only USERNAME for now; IMAGE inputs need the upload pipeline (later phase).
    # `status`/`processed_at` are server-owned: extra="forbid" rejects them.
    input_type: Literal[InputType.USERNAME]
    input_value: Username


class InputResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    input_type: InputType
    input_value: str
    status: InputStatus
    created_at: UtcDatetime
    processed_at: UtcDatetime | None


class InvestigationSummary(BaseModel):
    id: int
    name: str
    status: InvestigationStatus
    total_inputs: int
    username_inputs: int
    pending_inputs: int
    ready_inputs: int
    failed_inputs: int = Field(description="Usernames whose last discovery got no answer from any source")
    processing_status: Literal["NO_INPUTS", "PENDING", "READY"]


class ProcessingResponse(BaseModel):
    investigation_id: int
    investigation_status: InvestigationStatus
    status: Literal["READY"]
    processed_inputs: int = Field(description="Inputs moved from PENDING to READY by this request")
    total_inputs: int
    ready_inputs: int
    processed_at: UtcDatetime | None
