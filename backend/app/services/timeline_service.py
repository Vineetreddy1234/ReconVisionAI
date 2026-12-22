"""Investigation timeline: events derived from the investigation's real records and their own timestamps.

`sync_timeline` computes every event the stored records support and inserts the ones that are missing
(unique `event_key` per investigation), so it is idempotent and never invents an operation. It runs
after each state-changing action and can be triggered for backfill (`POST /timeline/sync`).
Events reference their record by cascading FK: deleting a record removes its events.

Review events: the current review of an item (status + `reviewed_at`) is derivable, so it is synced.
A reset to UNREVIEWED clears `reviewed_at`, so that transition is recorded when it happens.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.db.base import utc_now
from app.models import (
    Correlation,
    CorrelationType,
    Embedding,
    EmbeddingStatus,
    Evidence,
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
    TimelineEvent,
    TimelineEventType,
    User,
)
from app.models.timeline import ENTITY_COLUMNS
from app.osint.registry import known_platform
from app.services.embedding_service import ensure_open
from app.services.investigation_service import get_owned_investigation

E = TimelineEventType
CORRELATION_LABELS = {
    CorrelationType.USERNAME_MATCH: "Username match",
    CorrelationType.VISUAL_SIMILARITY: "Visual similarity",
    CorrelationType.SHARED_ATTRIBUTE: "Shared attribute",
    CorrelationType.PROFILE_LINK: "Profile link",
}
VERIFY = "Requires human verification."
_ORDER = {event_type: index for index, event_type in enumerate(TimelineEventType)}


@dataclass
class Derived:
    event_type: TimelineEventType
    key: str
    occurred_at: datetime
    title: str
    description: str
    entity: tuple[str, int] | None = None  # (column, id)
    details: dict[str, Any] = field(default_factory=dict)


def _naive(value: datetime) -> datetime:
    """Naive UTC, the form SQLite stores (aware values are converted, naive ones are already UTC)."""
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def _stamp(value: datetime) -> str:
    return _naive(value).isoformat(timespec="microseconds")


def _face_label(face: Face, file_name: str) -> str:
    return f"Face {face.face_index + 1} in {file_name}"


def _review_event(kind: str, item: Evidence | Correlation, label: str) -> Derived:
    event_type = E.EVIDENCE_REVIEWED if kind == "evidence" else E.CORRELATION_REVIEWED
    status = item.status.value.title()
    note = (
        "Accepting marks it as useful for this investigation; it does not establish identity."
        if item.status is ReviewStatus.ACCEPTED
        else ""
    )
    when = item.reviewed_at or utc_now()  # None only for a reset to UNREVIEWED, recorded as it happens
    return Derived(
        event_type, f"{event_type.value}:{kind}:{item.id}:{item.status.value}:{_stamp(when)}", when,
        f"{'Evidence' if kind == 'evidence' else 'Correlation'} reviewed",
        f"{label}: status changed to {status}. {note}{' ' + VERIFY if kind == 'correlation' else ''}".strip(),
        (f"{kind}_id", item.id), {"status": item.status.value},
    )  # fmt: skip


def derive_events(db: Session, investigation: Investigation) -> list[Derived]:
    """Every event the investigation's current records support, in a deterministic order."""
    inv = investigation.id
    events = [
        Derived(E.INVESTIGATION_CREATED, "INVESTIGATION_CREATED", investigation.created_at, "Investigation created",
                f'Investigation "{investigation.name}" was created.')
    ]  # fmt: skip

    inputs = {item.id: item for item in db.scalars(select(InvestigationInput).where(InvestigationInput.investigation_id == inv))}
    for item in inputs.values():
        if item.input_type is not InputType.USERNAME:
            continue
        entity = ("input_id", item.id)
        events.append(Derived(E.USERNAME_ADDED, f"USERNAME_ADDED:input:{item.id}", item.created_at, "Username added",
                              f"Username {item.input_value} was added to the investigation.", entity, {"username": item.input_value}))  # fmt: skip
        if item.processed_at is not None:
            events.append(Derived(E.INPUT_PROCESSED, f"INPUT_PROCESSED:input:{item.id}", item.processed_at, "Input processed",
                                  f"Username {item.input_value} was validated and marked ready for discovery.", entity,
                                  {"username": item.input_value}))  # fmt: skip

    for profile, source_name in db.execute(
        select(Profile, Source.name).join(Source, Profile.source_id == Source.id).where(Profile.investigation_id == inv)
    ):
        platform = known_platform(profile.connector) if profile.connector else source_name
        searched = inputs[profile.input_id].input_value if profile.input_id in inputs else profile.username
        events.append(Derived(E.PROFILE_DISCOVERED, f"PROFILE_DISCOVERED:profile:{profile.id}", profile.discovered_at,
                              "Profile discovered", f"{platform} profile found for username: {searched}. A potential match, not an identity.",
                              ("profile_id", profile.id), {"platform": platform, "username": profile.username, "url": profile.profile_url}))  # fmt: skip

    images = {image.id: image for image in db.scalars(select(Image).where(Image.investigation_id == inv))}
    faces = {face.id: face for face in db.scalars(select(Face).where(Face.image_id.in_(images)))} if images else {}
    face_counts: dict[int, int] = defaultdict(int)
    for face in faces.values():
        face_counts[face.image_id] += 1
    for image in images.values():
        entity = ("image_id", image.id)
        events.append(Derived(E.IMAGE_UPLOADED, f"IMAGE_UPLOADED:image:{image.id}", image.created_at, "Image uploaded",
                              f"{image.file_name} was uploaded ({image.source_type.value.lower().replace('_', ' ')}).", entity,
                              {"file_name": image.file_name}))  # fmt: skip
        if image.processed_at is not None and image.status in (ImageStatus.READY, ImageStatus.FAILED):
            count = face_counts[image.id]
            text = (
                f"{image.file_name} processed successfully. {count} face{'' if count == 1 else 's'} detected."
                if image.status is ImageStatus.READY
                else f"{image.file_name} could not be analysed: {image.processing_error or 'unknown reason'}."
            )
            events.append(Derived(E.IMAGE_PROCESSED, f"IMAGE_PROCESSED:image:{image.id}", image.processed_at, "Image processed",
                                  text, entity, {"status": image.status.value, "face_count": count}))  # fmt: skip
    for face in faces.values():
        file_name = images[face.image_id].file_name
        events.append(Derived(E.FACE_DETECTED, f"FACE_DETECTED:face:{face.id}", face.created_at, "Face detected",
                              f"{_face_label(face, file_name)} was detected (quality {face.quality_score or 0:.2f}). A face region, not an identity.",
                              ("face_id", face.id), {"image_id": face.image_id, "face_index": face.face_index}))  # fmt: skip

    if faces:
        for embedding in db.scalars(select(Embedding).where(Embedding.face_id.in_(faces), Embedding.status == EmbeddingStatus.READY)):
            face = faces[embedding.face_id]
            events.append(Derived(E.EMBEDDING_GENERATED, f"EMBEDDING_GENERATED:embedding:{embedding.id}", embedding.updated_at,
                                  "Embedding generated", f"{_face_label(face, images[face.image_id].file_name)} was prepared for face comparison.", ("face_id", face.id),
                                  {"model": f"{embedding.model_name}_{embedding.model_version}"}))  # fmt: skip

    searches: dict[tuple[int, str, str], list[SimilarityResult]] = defaultdict(list)
    for result in db.scalars(select(SimilarityResult).where(SimilarityResult.investigation_id == inv)):
        searches[(result.reference_face_id, result.model_name, _stamp(result.created_at))].append(result)
        query, candidate = faces.get(result.reference_face_id), faces.get(result.candidate_face_id)
        if query is None or candidate is None:
            continue
        events.append(Derived(E.SIMILARITY_RESULT_CREATED, f"SIMILARITY_RESULT_CREATED:similarity:{result.id}", result.created_at,
                              "Similarity result created",
                              f"{_face_label(query, images[query.image_id].file_name)} produced a similarity result of "
                              f"{result.similarity_score:.2f} against {_face_label(candidate, images[candidate.image_id].file_name)}.",
                              ("similarity_result_id", result.id), {"similarity_score": round(result.similarity_score, 4), "model": result.model_name}))  # fmt: skip
    for (face_id, model, stamp), results in searches.items():
        if face_id not in faces:
            continue
        face = faces[face_id]
        events.append(Derived(E.SIMILARITY_SEARCHED, f"SIMILARITY_SEARCHED:face:{face_id}:{model}:{stamp}", results[0].created_at,
                              "Similarity search completed",
                              f"Search for {_face_label(face, images[face.image_id].file_name)} stored {len(results)} "
                              f"result{'' if len(results) == 1 else 's'}.",
                              ("face_id", face_id), {"results": len(results), "model": model}))  # fmt: skip

    evidence = {item.id: item for item in db.scalars(select(Evidence).where(Evidence.investigation_id == inv))}
    for item in evidence.values():
        events.append(Derived(E.EVIDENCE_CREATED, f"EVIDENCE_CREATED:evidence:{item.id}", item.created_at, "Evidence created",
                              f"{item.title}.", ("evidence_id", item.id), {"evidence_type": item.evidence_type.value}))  # fmt: skip
        if item.status is not ReviewStatus.UNREVIEWED and item.reviewed_at is not None:
            events.append(_review_event("evidence", item, item.title))

    evidence_a, evidence_b = aliased(Evidence), aliased(Evidence)
    for item, a_title, b_title in db.execute(
        select(Correlation, evidence_a.title, evidence_b.title)
        .join(evidence_a, Correlation.evidence_a_id == evidence_a.id)
        .join(evidence_b, Correlation.evidence_b_id == evidence_b.id)
        .where(Correlation.investigation_id == inv)
    ):
        label = CORRELATION_LABELS[item.correlation_type]
        events.append(Derived(E.CORRELATION_CREATED, f"CORRELATION_CREATED:correlation:{item.id}", item.created_at,
                              "Potential correlation created",
                              f"{label} between {a_title} and {b_title}. Strength: {item.strength:.2f}. {VERIFY}",
                              ("correlation_id", item.id), {"correlation_type": item.correlation_type.value, "strength": item.strength}))  # fmt: skip
        if item.status is not ReviewStatus.UNREVIEWED and item.reviewed_at is not None:
            events.append(_review_event("correlation", item, f"{label} correlation"))

    events.sort(key=lambda e: (_naive(e.occurred_at), _ORDER[e.event_type], e.key))
    return events


def _add(db: Session, investigation_id: int, event: Derived) -> None:
    db.add(
        TimelineEvent(
            investigation_id=investigation_id, event_type=event.event_type, event_key=event.key, title=event.title,
            description=event.description, occurred_at=event.occurred_at, details=event.details or None,
            **({event.entity[0]: event.entity[1]} if event.entity else {}),
        )
    )  # fmt: skip


@dataclass(frozen=True)
class SyncResult:
    created: int
    existing: int


def sync_timeline(db: Session, investigation: Investigation) -> SyncResult:
    """Insert missing events. Existing events are never rewritten (their original time is kept). Caller commits."""
    db.flush()
    known = set(db.scalars(select(TimelineEvent.event_key).where(TimelineEvent.investigation_id == investigation.id)))
    derived = derive_events(db, investigation)
    created = 0
    for event in derived:
        if event.key not in known:
            known.add(event.key)
            _add(db, investigation.id, event)
            created += 1
    return SyncResult(created, len(derived) - created)


def record_activity(db: Session, investigation_id: int) -> None:
    """Called by API routes after a state-changing action has committed (ownership already checked)."""
    investigation = db.get(Investigation, investigation_id)
    if investigation is not None:
        sync_timeline(db, investigation)
        db.commit()


def record_review(db: Session, item: Evidence | Correlation, kind: str, label: str) -> None:
    """After a review change: ACCEPTED/DISMISSED are derivable by sync; a reset to UNREVIEWED is recorded now."""
    if item.status is ReviewStatus.UNREVIEWED:
        _add(db, item.investigation_id, _review_event(kind, item, label))
    record_activity(db, item.investigation_id)


def sync_owned(db: Session, owner: User, investigation_id: int) -> tuple[SyncResult, int]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    ensure_open(investigation, "synchronize its timeline")
    result = sync_timeline(db, investigation)
    db.commit()
    total = db.scalar(select(func.count()).where(TimelineEvent.investigation_id == investigation.id)) or 0
    return result, total


def list_events(
    db: Session,
    owner: User,
    investigation_id: int,
    page: int,
    page_size: int,
    event_types: list[TimelineEventType] | None = None,
    entity_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> tuple[list[TimelineEvent], int]:
    """Newest first; ties broken by id, so pagination is stable."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    query = select(TimelineEvent).where(TimelineEvent.investigation_id == investigation.id)
    if event_types:
        query = query.where(TimelineEvent.event_type.in_(event_types))
    if entity_type is not None:
        column = ENTITY_COLUMNS[entity_type][0]
        query = query.where(getattr(TimelineEvent, column).is_not(None))
    if since is not None:
        query = query.where(TimelineEvent.occurred_at >= _naive(since))
    if until is not None:
        query = query.where(TimelineEvent.occurred_at <= _naive(until))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(TimelineEvent.occurred_at.desc(), TimelineEvent.id.desc()).limit(page_size).offset((page - 1) * page_size)
    )
    return list(rows), total
