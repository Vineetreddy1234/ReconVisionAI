"""Face embeddings for an investigation's detected faces (local SFace model, no network).

A face's embedding status is READY or FAILED (stored), or PENDING when no row exists for the current
model. Generation processes only pending and failed faces, so repeat runs are cheap and never duplicate.
"""

import logging
import time
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.cv.detection import DetectorUnavailable, FaceDetector, decode_oriented_bgr, detection_view, get_face_detector
from app.cv.embedding import (
    SFACE_INFO,
    EmbeddingModelInfo,
    EmbeddingModelUnavailable,
    FaceEmbedder,
    FaceNotAligned,
    get_face_embedder,
    landmarks_for,
    to_bytes,
)
from app.cv.storage import ImageStorage, get_image_storage
from app.db.base import utc_now
from app.models import Embedding, EmbeddingStatus, Face, Image, ImageStatus, Investigation, InvestigationStatus, User
from app.services.errors import ConflictError, ServiceUnavailableError
from app.services.investigation_service import get_owned_investigation
from app.services.run_guard import RunGuard

logger = logging.getLogger("app.similarity")

embedding_guard = RunGuard("Embedding generation is already running for this investigation")

MODEL_NOT_INSTALLED = "The face embedding model is not installed on this server"


@dataclass(frozen=True)
class EmbeddingPipeline:
    storage: ImageStorage
    detector: FaceDetector | None
    embedder: FaceEmbedder | None
    info: EmbeddingModelInfo = SFACE_INFO


def get_embedding_pipeline() -> EmbeddingPipeline:
    """FastAPI dependency. Missing models are reported per request (503), never at import time."""
    try:
        detector: FaceDetector | None = get_face_detector()
    except DetectorUnavailable:
        detector = None
    try:
        embedder: FaceEmbedder | None = get_face_embedder()
    except EmbeddingModelUnavailable:
        embedder = None
    return EmbeddingPipeline(get_image_storage(), detector, embedder)


def ensure_open(investigation: Investigation, action: str) -> None:
    if investigation.status in (InvestigationStatus.COMPLETED, InvestigationStatus.ARCHIVED):
        raise ConflictError(f"A {investigation.status.value.lower()} investigation cannot {action}; set it to ACTIVE first")


def _faces_with_embeddings(db: Session, investigation_id: int, info: EmbeddingModelInfo):  # noqa: ANN202
    """(face, image, embedding-or-None) for every detected face in the investigation's READY images."""
    return db.execute(
        select(Face, Image, Embedding)
        .join(Image, Face.image_id == Image.id)
        .outerjoin(
            Embedding,
            and_(
                Embedding.face_id == Face.id,
                Embedding.model_name == info.name,
                Embedding.model_version == info.version,
            ),
        )
        .where(Image.investigation_id == investigation_id, Image.status == ImageStatus.READY)
        .order_by(Image.id, Face.face_index)
    ).all()


def embedding_state(embedding: Embedding | None) -> str:
    return embedding.status.value if embedding is not None else "PENDING"


@dataclass(frozen=True)
class EmbeddingCounts:
    total_faces: int
    ready: int
    failed: int
    pending: int


def embedding_status(db: Session, owner: User, investigation_id: int, info: EmbeddingModelInfo) -> EmbeddingCounts:
    investigation = get_owned_investigation(db, owner, investigation_id)
    states = [embedding_state(embedding) for _, _, embedding in _faces_with_embeddings(db, investigation.id, info)]
    return EmbeddingCounts(len(states), states.count("READY"), states.count("FAILED"), states.count("PENDING"))


def list_faces(db: Session, owner: User, investigation_id: int, info: EmbeddingModelInfo):  # noqa: ANN201
    investigation = get_owned_investigation(db, owner, investigation_id)
    return _faces_with_embeddings(db, investigation.id, info)


@dataclass(frozen=True)
class EmbeddingRun:
    faces_processed: int
    embeddings_created: int
    failed: int
    already_processed: int
    duration_ms: int


def generate_embeddings(db: Session, owner: User, investigation_id: int, pipeline: EmbeddingPipeline) -> EmbeddingRun:
    investigation = get_owned_investigation(db, owner, investigation_id)
    ensure_open(investigation, "generate embeddings")
    if pipeline.embedder is None:
        raise ServiceUnavailableError(MODEL_NOT_INSTALLED)
    if pipeline.detector is None:
        raise ServiceUnavailableError("Face detection is unavailable on this server")
    rows = _faces_with_embeddings(db, investigation.id, pipeline.info)
    if not rows:
        raise ConflictError("No detected faces to process; upload images with faces first")

    started = time.perf_counter()
    todo: dict[int, list[tuple[Face, Embedding | None]]] = defaultdict(list)
    images: dict[int, Image] = {}
    already = 0
    for face, image, embedding in rows:
        if embedding is not None and embedding.status is EmbeddingStatus.READY:
            already += 1
        else:
            todo[image.id].append((face, embedding))
            images[image.id] = image

    created = failed = 0
    with embedding_guard.exclusive(investigation.id):
        for image_id, faces in todo.items():
            for face, error, vector in _embed_image_faces(images[image_id], faces, pipeline):
                _store(db, face, faces, pipeline.info, vector, error)
                created, failed = (created + 1, failed) if error is None else (created, failed + 1)
            db.commit()  # per image: progress survives a later failure

    duration_ms = round((time.perf_counter() - started) * 1000)
    logger.info(
        "embeddings_generated investigation=%s faces=%s created=%s failed=%s already=%s duration_ms=%s",
        investigation.id, created + failed, created, failed, already, duration_ms,
    )  # fmt: skip
    return EmbeddingRun(created + failed, created, failed, already, duration_ms)


def _embed_image_faces(image: Image, faces: list[tuple[Face, Embedding | None]], pipeline: EmbeddingPipeline):  # noqa: ANN202
    """Yield (face, safe error or None, vector or None). One bad face never stops the others."""
    assert pipeline.detector is not None and pipeline.embedder is not None
    try:
        view, scale = detection_view(decode_oriented_bgr(pipeline.storage.read(image.file_path)))
        rows = [raw.row for raw in pipeline.detector.detect(view) if raw.row is not None]
    except Exception as exc:  # unreadable/corrupt stored file, detector failure
        logger.warning("embedding_image_error image=%s error_type=%s", image.id, type(exc).__name__)
        for face, _ in faces:
            yield face, "The image could not be read for embedding", None
        return
    for face, _ in faces:
        try:
            landmarks = landmarks_for((face.x, face.y, face.width, face.height), scale, rows)
            vector = pipeline.embedder.embed(view, landmarks)
            if vector.shape != (pipeline.info.dimension,):
                raise ValueError("unexpected embedding dimension")
            yield face, None, vector
        except FaceNotAligned:
            yield face, "The face could not be aligned for embedding", None
        except Exception as exc:
            logger.warning("embedding_face_error face=%s error_type=%s", face.id, type(exc).__name__)
            yield face, "Embedding generation failed for this face", None


def _store(db: Session, face: Face, faces: list[tuple[Face, Embedding | None]], info: EmbeddingModelInfo, vector, error: str | None) -> None:  # noqa: ANN001
    existing = next(embedding for candidate, embedding in faces if candidate.id == face.id)
    embedding = existing or Embedding(face_id=face.id, model_name=info.name, model_version=info.version, dimension=info.dimension)
    if existing is None:
        db.add(embedding)
    embedding.status = EmbeddingStatus.FAILED if error else EmbeddingStatus.READY
    embedding.vector = None if error else to_bytes(vector)
    embedding.processing_error = error
    embedding.updated_at = utc_now()
