"""Visual similarity search between detected faces of ONE investigation (the caller's own data only).

score = cosine(query, candidate) on L2-normalised SFace vectors, in [-1, 1]. Candidates are ranked by
score (ties by face id), filtered by `threshold`, cut to `top_k`. A score is visual similarity between
two image regions: a lead for human review, never evidence that two faces are the same person.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.cv.embedding import EmbeddingModelInfo, from_bytes
from app.db.base import utc_now
from app.models import Embedding, EmbeddingStatus, Face, Image, SimilarityResult, User
from app.services.embedding_service import ensure_open
from app.services.errors import ConflictError, NotFoundError
from app.services.investigation_service import get_owned_investigation

logger = logging.getLogger("app.similarity")

TOP_K_MAX = 50


def cosine_similarities(query: np.ndarray, candidates: np.ndarray) -> np.ndarray:
    """Cosine similarity of one vector against each row. Re-normalises defensively, so stored vectors
    that are already unit length give exactly their dot product."""
    query = np.asarray(query, dtype=np.float64)
    candidates = np.asarray(candidates, dtype=np.float64)
    query = query / np.linalg.norm(query)
    candidates = candidates / np.linalg.norm(candidates, axis=1, keepdims=True)
    return np.clip(candidates @ query, -1.0, 1.0)


def rank(face_ids: list[int], scores: np.ndarray, threshold: float, top_k: int) -> list[tuple[int, float]]:
    ranked = sorted(zip(face_ids, (float(s) for s in scores), strict=True), key=lambda pair: (-pair[1], pair[0]))
    return [(face_id, score) for face_id, score in ranked if score >= threshold][:top_k]


@dataclass(frozen=True)
class Candidate:
    face: Face
    image: Image
    similarity_score: float
    computed_at: datetime


@dataclass(frozen=True)
class SearchOutcome:
    query_face: Face
    candidates_considered: int
    results: list[Candidate]
    search_ms: float


def _owned_face(db: Session, owner: User, investigation_id: int, face_id: int):  # noqa: ANN202
    investigation = get_owned_investigation(db, owner, investigation_id)
    face = db.scalar(
        select(Face).join(Image, Face.image_id == Image.id).where(Face.id == face_id, Image.investigation_id == investigation.id)
    )
    if face is None:
        raise NotFoundError("Face not found")
    return investigation, face


def _ready(info: EmbeddingModelInfo):  # noqa: ANN202
    return (
        Embedding.status == EmbeddingStatus.READY,
        Embedding.model_name == info.name,
        Embedding.model_version == info.version,
    )


def search_similar(
    db: Session, owner: User, investigation_id: int, face_id: int, top_k: int, threshold: float, info: EmbeddingModelInfo
) -> SearchOutcome:
    investigation, face = _owned_face(db, owner, investigation_id, face_id)
    ensure_open(investigation, "run similarity searches")
    query = db.scalar(select(Embedding).where(Embedding.face_id == face.id, *_ready(info)))
    if query is None or query.vector is None:
        raise ConflictError("This face has no embedding yet; generate embeddings first")

    started = time.perf_counter()
    rows = db.execute(
        select(Embedding.face_id, Embedding.vector)
        .join(Face, Embedding.face_id == Face.id)
        .join(Image, Face.image_id == Image.id)
        .where(Image.investigation_id == investigation.id, Face.id != face.id, *_ready(info))
        .where(Embedding.dimension == query.dimension)  # never compare vectors of different shapes
    ).all()
    matches: list[tuple[int, float]] = []
    if rows:
        scores = cosine_similarities(from_bytes(query.vector), np.stack([from_bytes(vector) for _, vector in rows]))
        matches = rank([candidate_id for candidate_id, _ in rows], scores, threshold, top_k)
    search_ms = (time.perf_counter() - started) * 1000

    # The stored results for this query face are exactly the latest search, never appended to. Rows for
    # candidates that are still found are updated in place so their ids (referenced by evidence) stay stable.
    scope = (
        SimilarityResult.investigation_id == investigation.id,
        SimilarityResult.reference_face_id == face.id,
        SimilarityResult.model_name == info.key,
    )
    existing = {row.candidate_face_id: row for row in db.scalars(select(SimilarityResult).where(*scope))}
    computed_at = utc_now()
    for candidate_id, score in matches:
        row = existing.pop(candidate_id, None) or SimilarityResult(
            investigation_id=investigation.id, reference_face_id=face.id, candidate_face_id=candidate_id, model_name=info.key
        )
        row.similarity_score = score
        row.distance = max(0.0, 1.0 - score)  # cosine distance
        row.created_at = computed_at
        db.add(row)
    if existing:
        db.execute(delete(SimilarityResult).where(SimilarityResult.id.in_([row.id for row in existing.values()])))
    db.commit()
    logger.info(
        "similarity_search investigation=%s face=%s candidates=%s results=%s search_ms=%.2f",
        investigation.id, face.id, len(rows), len(matches), search_ms,
    )  # fmt: skip
    return SearchOutcome(face, len(rows), stored_results(db, owner, investigation_id, face_id, info), round(search_ms, 2))


def stored_results(db: Session, owner: User, investigation_id: int, face_id: int, info: EmbeddingModelInfo) -> list[Candidate]:
    investigation, face = _owned_face(db, owner, investigation_id, face_id)
    rows = db.execute(
        select(SimilarityResult, Face, Image)
        .join(Face, SimilarityResult.candidate_face_id == Face.id)
        .join(Image, Face.image_id == Image.id)
        .where(
            SimilarityResult.investigation_id == investigation.id,
            SimilarityResult.reference_face_id == face.id,
            SimilarityResult.model_name == info.key,
            Image.investigation_id == investigation.id,  # candidates can only be the owner's own faces
        )
        .order_by(SimilarityResult.similarity_score.desc(), SimilarityResult.candidate_face_id)
    ).all()
    return [Candidate(candidate, image, result.similarity_score, result.created_at) for result, candidate, image in rows]
