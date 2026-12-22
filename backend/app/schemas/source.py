from pydantic import BaseModel, ConfigDict

from app.models import SourceType


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    source_type: SourceType
    base_url: str | None
    description: str | None
