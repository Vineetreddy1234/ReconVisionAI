"""Evidence: system-generated records that point at what an investigation already holds.

Evidence is synced from the investigation's own rows (searched usernames, discovered profiles, READY
images, detected faces, stored similarity results). Each item references its subject by foreign key and
records provenance (where from, when observed); it never copies files, vectors or pages. Re-syncing
updates descriptions in place and keeps the investigator's review status. There is no endpoint to
create evidence from arbitrary client input.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.cv.embedding import EmbeddingModelInfo
from app.db.base import utc_now
from app.models import (
    Evidence,
    EvidenceType,
    Face,
    Image,
    ImageStatus,
    InputType,
    Investigation,
    InvestigationInput,
    Profile,
    ReviewStatus,
    SimilarityResult,
    Source,
    User,
)
from app.osint.registry import known_platform
from app.services.embedding_service import ensure_open
from app.services.errors import NotFoundError
from app.services.investigation_service import get_owned_investigation


@dataclass
class Observed:
    """What the sync would write for one subject."""

    evidence_type: EvidenceType
    subject: tuple[str, int]  # (column, id)
    title: str
    observed_at: datetime
    description: str | None = None
    url: str | None = None
    sha256: str | None = None
    source_id: int | None = None
    details: dict[str, Any] | None = None


@dataclass(frozen=True)
class SyncResult:
    by_subject: dict[tuple[str, int], Evidence]
    created: int
    updated: int
    removed: int


def _observe(db: Session, investigation: Investigation, info: EmbeddingModelInfo) -> list[Observed]:
    observed: list[Observed] = []
    for item in db.scalars(
        select(InvestigationInput)
        .where(InvestigationInput.investigation_id == investigation.id, InvestigationInput.input_type == InputType.USERNAME)
        .order_by(InvestigationInput.id)
    ):
        observed.append(
            Observed(
                EvidenceType.USERNAME, ("input_id", item.id), f"Searched username: {item.input_value}", item.created_at,
                description="A username supplied by the investigator.",
                details={"username": item.input_value, "input_status": item.status.value},
            )
        )  # fmt: skip

    for profile, source_name in db.execute(
        select(Profile, Source.name)
        .join(Source, Profile.source_id == Source.id)
        .where(Profile.investigation_id == investigation.id)
        .order_by(Profile.id)
    ):
        platform = known_platform(profile.connector) if profile.connector else source_name
        metadata = profile.metadata_ or {}
        observed.append(
            Observed(
                EvidenceType.PROFILE, ("profile_id", profile.id), f"{platform} profile: {profile.username}",
                profile.last_seen_at or profile.discovered_at,
                description=f"A public {platform} profile returned by the {profile.connector or source_name} connector. A potential match, not an identity.",
                url=profile.profile_url, source_id=profile.source_id,
                details={
                    "platform": platform, "connector": profile.connector, "source": source_name,
                    "username": profile.username, "display_name": profile.display_name,
                    "website_url": metadata.get("website_url"), "input_id": profile.input_id,
                    "discovered_at": profile.discovered_at.isoformat(),
                },
            )
        )  # fmt: skip

    images = list(
        db.scalars(
            select(Image)
            .where(Image.investigation_id == investigation.id, Image.status == ImageStatus.READY)
            .order_by(Image.id)
        )
    )
    for image in images:
        observed.append(
            Observed(
                EvidenceType.IMAGE, ("image_id", image.id), f"Image: {image.file_name}", image.created_at,
                description="An image uploaded to this investigation by the investigator.",
                sha256=image.sha256,
                details={
                    "file_name": image.file_name, "width": image.width, "height": image.height,
                    "source_type": image.source_type.value, "face_count": len(image.faces),
                },
            )
        )  # fmt: skip
        for face in image.faces:
            observed.append(
                Observed(
                    EvidenceType.FACE, ("face_id", face.id), f"Face {face.face_index + 1} in {image.file_name}", face.created_at,
                    description="A face region found by local face detection. A region of an image, not an identity.",
                    details={
                        "image_id": image.id, "image_file_name": image.file_name, "face_index": face.face_index,
                        "box": {"x": face.x, "y": face.y, "width": face.width, "height": face.height},
                        "quality_score": face.quality_score,
                    },
                )
            )  # fmt: skip

    candidate_face = aliased(Face)
    for result, reference, candidate in db.execute(
        select(SimilarityResult, Face, candidate_face)
        .join(Face, SimilarityResult.reference_face_id == Face.id)
        .join(candidate_face, SimilarityResult.candidate_face_id == candidate_face.id)
        .where(SimilarityResult.investigation_id == investigation.id, SimilarityResult.model_name == info.key)
        .order_by(SimilarityResult.id)
    ):
        observed.append(_similarity_observed(result, reference, candidate, info))
    return observed


def _similarity_observed(result: SimilarityResult, reference: Face, candidate: Face, info: EmbeddingModelInfo) -> Observed:
    return Observed(
        EvidenceType.SIMILARITY_RESULT, ("similarity_result_id", result.id),
        f"Similarity {result.similarity_score:.3f}: face {reference.id} vs face {candidate.id}", result.created_at,
        description="A stored visual-similarity search result (cosine similarity of face embeddings). Not an identity match.",
        details={
            "similarity_score": round(result.similarity_score, 4), "distance": result.distance, "metric": "cosine",
            "model": info.key, "model_name": info.name, "model_version": info.version,
            "query_face_id": reference.id, "query_image_id": reference.image_id,
            "candidate_face_id": candidate.id, "candidate_image_id": candidate.image_id,
        },
    )  # fmt: skip


_SYNCED = ("evidence_type", "title", "observed_at", "description", "url", "sha256", "source_id", "details")


def sync_evidence(db: Session, investigation: Investigation, info: EmbeddingModelInfo) -> SyncResult:
    """Create/update evidence for every current subject; drop unreviewed evidence whose subject no longer
    qualifies (e.g. results of another model). Reviewed evidence is never deleted here. Caller commits."""
    existing = {item.subject: item for item in db.scalars(select(Evidence).where(Evidence.investigation_id == investigation.id))}
    by_subject: dict[tuple[str, int], Evidence] = {}
    created = updated = 0
    for observed in _observe(db, investigation, info):
        evidence = existing.pop(observed.subject, None)
        if evidence is None:
            evidence = Evidence(investigation_id=investigation.id, **{observed.subject[0]: observed.subject[1]})
            db.add(evidence)
            created += 1
        elif any(_differs(getattr(evidence, field), getattr(observed, field)) for field in _SYNCED):
            updated += 1
        for field in _SYNCED:
            setattr(evidence, field, getattr(observed, field))
        by_subject[observed.subject] = evidence
    removed = 0
    for subject, evidence in existing.items():
        if evidence.status is ReviewStatus.UNREVIEWED:
            db.delete(evidence)
            removed += 1
        else:
            by_subject[subject] = evidence
    db.flush()
    return SyncResult(by_subject, created, updated, removed)


def _differs(current: Any, new: Any) -> bool:
    if isinstance(current, datetime) and isinstance(new, datetime):  # SQLite returns naive UTC
        return current.replace(tzinfo=None) != new.replace(tzinfo=None)
    return current != new


EvidenceRow = tuple[Evidence, str | None]  # (evidence, source name)


def _query(investigation_id: int):  # noqa: ANN202 - a SQLAlchemy Select
    return (
        select(Evidence, Source.name)
        .outerjoin(Source, Evidence.source_id == Source.id)
        .where(Evidence.investigation_id == investigation_id)
    )


def list_evidence(
    db: Session,
    owner: User,
    investigation_id: int,
    limit: int,
    offset: int,
    evidence_type: EvidenceType | None = None,
    status: ReviewStatus | None = None,
) -> tuple[list[EvidenceRow], int]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    query = _query(investigation.id)
    if evidence_type is not None:
        query = query.where(Evidence.evidence_type == evidence_type)
    if status is not None:
        query = query.where(Evidence.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Evidence.id).limit(limit).offset(offset))
    return [(evidence, source) for evidence, source in rows], total


def get_evidence(db: Session, owner: User, investigation_id: int, evidence_id: int) -> EvidenceRow:
    investigation = get_owned_investigation(db, owner, investigation_id)
    row = db.execute(_query(investigation.id).where(Evidence.id == evidence_id)).first()
    if row is None:
        raise NotFoundError("Evidence not found")
    return row[0], row[1]


def review_evidence(db: Session, owner: User, investigation_id: int, evidence_id: int, status: ReviewStatus) -> EvidenceRow:
    evidence, source = get_evidence(db, owner, investigation_id, evidence_id)
    ensure_open(evidence.investigation, "review evidence")
    set_review(evidence, status)
    db.commit()
    return evidence, source


def set_review(item: Any, status: ReviewStatus) -> None:
    """ACCEPTED means "useful for this investigation", never "same person"."""
    if item.status is not status:
        item.status = status
        item.reviewed_at = None if status is ReviewStatus.UNREVIEWED else utc_now()
