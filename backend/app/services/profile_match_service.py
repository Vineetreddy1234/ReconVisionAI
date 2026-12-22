"""Matching discovered profiles' photos against the images uploaded to an investigation.

A profile matches when any uploaded image is the same picture as its photo (resized or re-encoded copies
count; app/cv/picture_hash.py), or when any uploaded face looks like the face in its photo. At discovery
each photo is reduced to that picture fingerprint plus one face embedding (largest face); the photo itself
is not kept. Matches are worked out when profiles are read, so new uploads count immediately.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cv.detection import decode_oriented_bgr, detection_view
from app.cv.embedding import EmbeddingModelInfo, FaceNotAligned, from_bytes, normalize, to_bytes
from app.cv.picture_hash import picture_hash, same_picture
from app.cv.storage import get_image_storage
from app.models import Embedding, EmbeddingStatus, Face, Image, ImageSourceType, ImageStatus, Profile
from app.osint.models import CheckResult
from app.osint.registry import ConnectorRegistry
from app.services.embedding_service import EmbeddingPipeline

logger = logging.getLogger(__name__)

PHOTO_FACE, PHOTO_NO_FACE, PHOTO_UNAVAILABLE = "FACE", "NO_FACE", "UNAVAILABLE"
MatchReason = Literal["SAME_PICTURE", "FACE"]
# MATCH / NO_MATCH, or NOT_COMPARED when the profile has no usable photo (none, or found before matching existed).
MatchResult = Literal["MATCH", "NO_MATCH", "NOT_COMPARED"]


def photo_embedding(data: bytes, pipeline: EmbeddingPipeline) -> tuple[str, bytes | None]:
    """(photo status, normalized embedding bytes) for the largest face in a photo."""
    if pipeline.detector is None or pipeline.embedder is None:
        return PHOTO_UNAVAILABLE, None
    try:
        view, _ = detection_view(decode_oriented_bgr(data))
        detections = [raw for raw in pipeline.detector.detect(view) if raw.row is not None]
        if not detections:
            return PHOTO_NO_FACE, None
        largest = max(detections, key=lambda raw: raw.width * raw.height)
        vector = normalize(pipeline.embedder.embed(view, largest.row))
    except FaceNotAligned:
        return PHOTO_NO_FACE, None
    except Exception as exc:  # undecodable photo, model failure: treat as "couldn't check"
        logger.warning("profile_photo_error error_type=%s", type(exc).__name__)
        return PHOTO_UNAVAILABLE, None
    if vector.shape != (pipeline.info.dimension,):
        return PHOTO_UNAVAILABLE, None
    return PHOTO_FACE, to_bytes(vector)


def store_photos(
    db: Session, investigation_id: int, results: Iterable[CheckResult], registry: ConnectorRegistry, pipeline: EmbeddingPipeline
) -> None:
    """Record the photo status (and face embedding) of every profile a discovery run returned."""
    profiles = {p.profile_url: p for p in db.scalars(select(Profile).where(Profile.investigation_id == investigation_id))}
    for result in results:
        connector = registry.get(result.connector)
        for candidate in result.candidates:
            profile = profiles.get(connector.canonical_profile_url(candidate.profile_url))
            if profile is None:
                continue
            if candidate.photo is None:
                status, vector = PHOTO_UNAVAILABLE, None
            else:
                status, vector = photo_embedding(candidate.photo, pipeline)
            profile.photo_status, profile.photo_vector = status, vector
            profile.photo_model = pipeline.info.key if vector is not None else None
            profile.photo_hash = picture_hash(candidate.photo) if candidate.photo is not None else None
    db.commit()


@lru_cache(maxsize=4096)
def _stored_picture_hash(sha256: str, file_path: str) -> str | None:
    """Fingerprint of an uploaded file; cached by content hash, since stored files never change."""
    try:
        return picture_hash(get_image_storage().read(file_path))
    except OSError:
        return None


@dataclass(frozen=True)
class ProfileComparison:
    profile: Profile
    result: MatchResult
    reason: MatchReason | None  # why it matched
    score: float | None  # best face similarity, when faces were compared


@dataclass(frozen=True)
class ImageMatches:
    image: Image
    comparisons: list[ProfileComparison]  # every discovered profile, matches first


@dataclass(frozen=True)
class MatchRun:
    images: list[ImageMatches]
    profiles_compared: int  # profiles whose photo could be compared
    profiles_not_checked: int  # found before photo matching existed: run discovery again


def match_images(db: Session, investigation_id: int, info: EmbeddingModelInfo, threshold: float) -> MatchRun:
    """Compare every uploaded image with every discovered profile's photo.

    A profile matches an image when the image is the same picture as the photo (resized or re-encoded
    copies count), or when a face in the image is at least `threshold` similar to the photo's face."""
    profiles = list(db.scalars(select(Profile).where(Profile.investigation_id == investigation_id).order_by(Profile.id)))
    comparable = [p for p in profiles if p.photo_hash or (p.photo_vector is not None and p.photo_model == info.key)]
    images = list(
        db.scalars(
            select(Image)
            .where(
                Image.investigation_id == investigation_id,
                Image.source_type == ImageSourceType.UPLOADED,
                Image.status == ImageStatus.READY,
            )
            .order_by(Image.id)
        )
    )
    faces = _faces_by_image(db, [image.id for image in images], info)
    results = []
    for image in images:
        picture = _stored_picture_hash(image.sha256, image.file_path)
        vectors = faces.get(image.id)
        comparisons = []
        for profile in profiles:
            if profile not in comparable:
                comparisons.append(ProfileComparison(profile, "NOT_COMPARED", None, None))
                continue
            score = _best_face_score(profile, vectors, info)
            if same_picture(profile.photo_hash, picture):
                comparisons.append(ProfileComparison(profile, "MATCH", "SAME_PICTURE", score))
            elif score is not None and score >= threshold:
                comparisons.append(ProfileComparison(profile, "MATCH", "FACE", score))
            else:
                comparisons.append(ProfileComparison(profile, "NO_MATCH", None, score))
        order = {"MATCH": 0, "NO_MATCH": 1, "NOT_COMPARED": 2}
        results.append(ImageMatches(image, sorted(comparisons, key=lambda c: order[c.result])))
    return MatchRun(results, len(comparable), sum(p.photo_status is None for p in profiles))


def _faces_by_image(db: Session, image_ids: list[int], info: EmbeddingModelInfo) -> dict[int, np.ndarray]:
    rows = db.execute(
        select(Face.image_id, Embedding.vector)
        .join(Face, Embedding.face_id == Face.id)
        .where(
            Face.image_id.in_(image_ids),
            Embedding.status == EmbeddingStatus.READY,
            Embedding.model_name == info.name,
            Embedding.model_version == info.version,
            Embedding.vector.is_not(None),
        )
    ).all()
    grouped: dict[int, list[np.ndarray]] = {}
    for image_id, vector in rows:
        grouped.setdefault(image_id, []).append(from_bytes(vector))
    return {image_id: np.stack(vectors) for image_id, vectors in grouped.items()}


def _best_face_score(profile: Profile, faces: np.ndarray | None, info: EmbeddingModelInfo) -> float | None:
    if faces is None or profile.photo_vector is None or profile.photo_model != info.key:
        return None
    vector = from_bytes(profile.photo_vector)
    if vector.shape[0] != faces.shape[1]:
        return None
    return round(float(np.max(faces @ vector)), 4)  # both sides are L2-normalized: dot = cosine
