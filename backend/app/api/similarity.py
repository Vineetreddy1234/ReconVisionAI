from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import CurrentUser, DbSession
from app.models import Face
from app.schemas.similarity import (
    EmbeddingModel,
    EmbeddingRunResponse,
    EmbeddingStatusResponse,
    FaceBox,
    InvestigationFace,
    SimilarityCandidate,
    SimilarityResponse,
    SimilaritySearchRequest,
    SimilaritySearchResponse,
)
from app.services import auto_analysis, embedding_service, similarity_service
from app.services.embedding_service import EmbeddingPipeline, get_embedding_pipeline
from app.services.similarity_service import Candidate
from app.services import timeline_service
from app.core.rate_limit import per_user

router = APIRouter(prefix="/investigations/{investigation_id}", tags=["Visual similarity"])

Pipeline = Annotated[EmbeddingPipeline, Depends(get_embedding_pipeline)]


def _model(pipeline: EmbeddingPipeline) -> EmbeddingModel:
    info = pipeline.info
    return EmbeddingModel(name=info.name, version=info.version, dimension=info.dimension, key=info.key)


def _box(face: Face) -> FaceBox:
    return FaceBox(x=face.x, y=face.y, width=face.width, height=face.height)


def _candidate(item: Candidate, query: Face) -> SimilarityCandidate:
    return SimilarityCandidate(
        face_id=item.face.id,
        face_index=item.face.face_index,
        image_id=item.image.id,
        image_file_name=item.image.file_name,
        image_width=item.image.width,
        image_height=item.image.height,
        image_source_type=item.image.source_type,
        image_created_at=item.image.created_at,
        box=_box(item.face),
        quality_score=item.face.quality_score,
        similarity_score=round(item.similarity_score, 4),
        same_image=item.image.id == query.image_id,
        computed_at=item.computed_at,
    )


@router.get("/embeddings/status", response_model=EmbeddingStatusResponse)
def embedding_status(investigation_id: int, user: CurrentUser, db: DbSession, pipeline: Pipeline) -> EmbeddingStatusResponse:
    """How many detected faces have an embedding for the current model (PENDING = none yet)."""
    counts = embedding_service.embedding_status(db, user, investigation_id, pipeline.info)
    return EmbeddingStatusResponse(
        investigation_id=investigation_id,
        model=_model(pipeline),
        model_available=pipeline.embedder is not None,
        total_faces=counts.total_faces,
        ready=counts.ready,
        failed=counts.failed,
        pending=counts.pending,
    )


@router.post("/embeddings/process", response_model=EmbeddingRunResponse)
def generate_embeddings(investigation_id: int, user: CurrentUser, db: DbSession, pipeline: Pipeline) -> EmbeddingRunResponse:
    """Generate embeddings locally for faces that have none (or whose last attempt failed). Repeatable;
    never duplicates. 503 if the model is not installed, 409 if there are no faces or the investigation is closed."""
    run = embedding_service.generate_embeddings(db, user, investigation_id, pipeline)
    timeline_service.record_activity(db, investigation_id)
    return EmbeddingRunResponse(
        investigation_id=investigation_id,
        model=_model(pipeline),
        faces_processed=run.faces_processed,
        embeddings_created=run.embeddings_created,
        failed=run.failed,
        already_processed=run.already_processed,
        duration_ms=run.duration_ms,
    )


@router.get("/faces", response_model=list[InvestigationFace])
def list_faces(investigation_id: int, user: CurrentUser, db: DbSession, pipeline: Pipeline) -> list[InvestigationFace]:
    """Every detected face in the investigation, with its embedding state (for choosing a query face)."""
    return [
        InvestigationFace(
            id=face.id,
            face_index=face.face_index,
            image_id=image.id,
            image_file_name=image.file_name,
            image_width=image.width,
            image_height=image.height,
            box=_box(face),
            quality_score=face.quality_score,
            embedding_status=embedding_service.embedding_state(embedding),  # type: ignore[arg-type]
            embedding_error=embedding.processing_error if embedding is not None else None,
        )
        for face, image, embedding in embedding_service.list_faces(db, user, investigation_id, pipeline.info)
    ]


@router.post("/faces/{face_id}/similarity", response_model=SimilaritySearchResponse,
             dependencies=[per_user("similarity", "similarity_searches_per_minute", 60)])
def search_similar(
    investigation_id: int, face_id: int, request: SimilaritySearchRequest, user: CurrentUser, db: DbSession, pipeline: Pipeline
) -> SimilaritySearchResponse:
    """Rank this investigation's other faces by visual similarity to the query face (cosine of embeddings).

    The query face is never its own result; faces from the same image are included and flagged.
    Results replace this face's previously stored results. Scores are leads for human review, not identity."""
    outcome = similarity_service.search_similar(db, user, investigation_id, face_id, request.top_k, request.threshold, pipeline.info)
    auto_analysis.refresh(db, user, investigation_id, pipeline)
    timeline_service.record_activity(db, investigation_id)
    return SimilaritySearchResponse(
        query_face_id=outcome.query_face.id,
        query_image_id=outcome.query_face.image_id,
        model=_model(pipeline),
        results=[_candidate(item, outcome.query_face) for item in outcome.results],
        top_k=request.top_k,
        threshold=request.threshold,
        candidates_considered=outcome.candidates_considered,
        search_ms=outcome.search_ms,
    )


@router.get("/faces/{face_id}/similarity", response_model=SimilarityResponse)
def stored_similarity(investigation_id: int, face_id: int, user: CurrentUser, db: DbSession, pipeline: Pipeline) -> SimilarityResponse:
    """The stored results of the latest search for this face."""
    results = similarity_service.stored_results(db, user, investigation_id, face_id, pipeline.info)
    query = db.get(Face, face_id)
    assert query is not None  # ownership was verified by stored_results
    return SimilarityResponse(
        query_face_id=query.id,
        query_image_id=query.image_id,
        model=_model(pipeline),
        results=[_candidate(item, query) for item in results],
    )
