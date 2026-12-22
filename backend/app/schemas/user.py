from pydantic import BaseModel, ConfigDict

from app.schemas.common import UtcDatetime


class UserResponse(BaseModel):
    """Public view of a user. Deliberately has no password/hash fields."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str | None
    first_name: str | None
    last_name: str | None
    username: str | None
    is_active: bool
    created_at: UtcDatetime
