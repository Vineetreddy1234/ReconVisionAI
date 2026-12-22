from pydantic import BaseModel, Field

from app.models import ImageSourceType, ImageStatus
from app.schemas.common import UtcDatetime


class ImageResponse(BaseModel):
    """Technical metadata only: no storage path and no EXIF."""

    id: int
    file_name: str = Field(description="Display name from the upload; never used as a storage path")
    mime_type: str
    file_size: int
    width: int | None
    height: int | None
    sha256: str
    source_type: ImageSourceType
    status: ImageStatus
    processing_error: str | None
    face_count: int
    created_at: UtcDatetime
    processed_at: UtcDatetime | None


class ImageListResponse(BaseModel):
    items: list[ImageResponse]
    total: int
    limit: int
    offset: int


class FaceResponse(BaseModel):
    """A detected face-like region, in original-image pixels (x = left, y = top). Not an identity."""

    id: int
    face_index: int
    x: int
    y: int
    width: int
    height: int
    quality_score: float | None = Field(description="Technical image-quality heuristic 0-1; not identity confidence")
