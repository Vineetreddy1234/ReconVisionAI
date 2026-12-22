from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import ReportStatus
from app.schemas.common import UtcDatetime

ReportFormat = Literal["pdf", "json", "xlsx", "csv"]


class ReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: ReportFormat = Field(description="pdf: report; json: complete export; xlsx: workbook; csv: ZIP of CSV files")


class ReportResponse(BaseModel):
    """Safe metadata only: the server-side file location is never returned."""

    id: int
    investigation_id: int
    format: ReportFormat
    status: ReportStatus = Field(description="COMPLETED means the file is ready to download")
    created_at: UtcDatetime
    generated_at: UtcDatetime | None
    file_size: int | None
    sha256: str | None = Field(description="SHA-256 of the generated file")
    mime_type: str
    filename: str = Field(description="Suggested download name (sanitized)")
    error: str | None


class ReportListResponse(BaseModel):
    items: list[ReportResponse]
    total: int
