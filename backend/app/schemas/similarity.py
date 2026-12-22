from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import ImageSourceType
from app.schemas.common import UtcDatetime

EmbeddingState = Literal["PENDING", "READY", "FAILED"]


class EmbeddingModel(BaseModel):
    name: str
    version: str
    dimension: int
    key: str = Field(description="Identifier stored with results; results of different models are never compared")


class EmbeddingStatusResponse(BaseModel):
    investigation_id: int
    model: EmbeddingModel
    model_available: bool
    total_faces: int
    ready: int
    failed: int
    pending: int


class EmbeddingRunResponse(BaseModel):
    investigation_id: int
    model: EmbeddingModel
    faces_processed: int = Field(description="Faces that were pending or had failed before this run")
    embeddings_created: int
    failed: int
    already_processed: int
    duration_ms: int


class FaceBox(BaseModel):
    x: int
    y: int
    width: int
    height: int


class InvestigationFace(BaseModel):
    """A detected face available as a similarity query. No vector is ever included."""

    id: int
    face_index: int
    image_id: int
    image_file_name: str
    image_width: int | None
    image_height: int | None
    box: FaceBox
    quality_score: float | None
    embedding_status: EmbeddingState
    embedding_error: str | None


class SimilaritySearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    top_k: int = Field(10, ge=1, le=50, description="Maximum number of candidates returned")
    threshold: float = Field(0.0, ge=0.0, le=1.0, description="Minimum similarity score shown; a display filter, not an identity test")


class SimilarityCandidate(BaseModel):
    """A potential visual match (lead for human review). Never an identity determination."""

    face_id: int
    face_index: int
    image_id: int
    image_file_name: str
    image_width: int | None
    image_height: int | None
    image_source_type: ImageSourceType
    image_created_at: UtcDatetime
    box: FaceBox
    quality_score: float | None
    similarity_score: float = Field(description="Cosine similarity of face embeddings, -1..1; not identity confidence")
    same_image: bool
    computed_at: UtcDatetime


class SimilarityResponse(BaseModel):
    query_face_id: int
    query_image_id: int
    model: EmbeddingModel
    metric: Literal["cosine"] = "cosine"
    results: list[SimilarityCandidate]


class SimilaritySearchResponse(SimilarityResponse):
    top_k: int
    threshold: float
    candidates_considered: int
    search_ms: float
