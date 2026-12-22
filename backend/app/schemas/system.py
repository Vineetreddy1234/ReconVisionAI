from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AppInfo(BaseModel):
    name: str
    version: str
    status: str


class HealthStatus(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: Literal["healthy", "unhealthy"]
    database: Literal["connected", "unavailable"]
    # "loaded" once `alembic upgrade head` has created every table; informational, not part of `status`.
    schema_: Literal["loaded", "not_migrated", "unknown"] = Field(alias="schema", serialization_alias="schema")
