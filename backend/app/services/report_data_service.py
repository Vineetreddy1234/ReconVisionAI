"""Report snapshot: one investigation's stored data as plain, JSON-ready structures.

Every export format (PDF, JSON, CSV, XLSX) is rendered from the same snapshot, so they cannot disagree.
The snapshot only reads: no discovery, no CV processing, no correlation run, no timeline sync.
It never contains passwords, tokens, file paths, storage details or embedding vectors.

Ordering (stable, so exports of the same state compare equal apart from report id and time):
inputs, sources, profiles, images, faces, embeddings, similarity results, evidence and correlations
by id; timeline events oldest first (occurred_at, then id); graph nodes and edges as graph_service
returns them (by node type then id; edges by id).
"""

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    SYMMETRIC_TYPES,
    Correlation,
    CorrelationType,
    Embedding,
    Evidence,
    Face,
    Image,
    Investigation,
    InvestigationInput,
    Profile,
    SimilarityResult,
    Source,
    TimelineEvent,
)
from app.osint.registry import known_platform
from app.services.graph_service import WEAK_BELOW, build_graph

REPORT_FORMAT = "reconvision-investigation"
REPORT_VERSION = "1.0"  # bump when the snapshot/export structure changes
VERIFICATION_NOTICE = "Potential correlation · Requires human verification"
METHODOLOGY = (
    "This report presents information observed, collected, processed or derived from records stored in the "
    "investigation. Correlation and visual similarity results are investigative leads and require human "
    "verification. They do not by themselves establish the identity of a person or prove ownership of an account."
)
SIMILARITY_NOTE = (
    "Similarity scores represent visual similarity under the stored model and are not identity probabilities. "
    "Correlation strength is the strength of an observed relationship under fixed rules, not a probability."
)
SUBJECT_TYPES = {
    "input_id": "USERNAME_INPUT",
    "profile_id": "PROFILE",
    "image_id": "IMAGE",
    "face_id": "FACE",
    "similarity_result_id": "SIMILARITY_RESULT",
}


def iso(value: datetime | None) -> str | None:
    """UTC ISO 8601 with a Z suffix (SQLite returns naive UTC)."""
    if value is None:
        return None
    value = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")  # fixed width: sorts as text


def _entity(item: TimelineEvent) -> tuple[str | None, int | None]:
    entity = item.entity
    return (entity[0], entity[1]) if entity else (None, None)


def build_snapshot(db: Session, investigation: Investigation, report_id: int | None, generated_at: datetime) -> dict[str, Any]:
    """Read everything once (callers run this in a single transaction) and return the snapshot."""
    inv = investigation.id
    inputs = list(db.scalars(select(InvestigationInput).where(InvestigationInput.investigation_id == inv).order_by(InvestigationInput.id)))
    usernames = {item.id: item.input_value for item in inputs}

    profile_rows = list(
        db.execute(
            select(Profile, Source).join(Source, Profile.source_id == Source.id).where(Profile.investigation_id == inv).order_by(Profile.id)
        )
    )
    sources = {source.id: source for _, source in profile_rows}  # only sources this investigation's records use

    images = list(db.scalars(select(Image).where(Image.investigation_id == inv).order_by(Image.id)))
    image_names = {image.id: image.file_name for image in images}
    faces = list(db.scalars(select(Face).where(Face.image_id.in_(image_names)).order_by(Face.id))) if images else []
    face_ids = [face.id for face in faces]
    face_counts = Counter(face.image_id for face in faces)
    embeddings = list(db.scalars(select(Embedding).where(Embedding.face_id.in_(face_ids)).order_by(Embedding.id))) if faces else []
    similarity = list(db.scalars(select(SimilarityResult).where(SimilarityResult.investigation_id == inv).order_by(SimilarityResult.id)))
    evidence = list(db.scalars(select(Evidence).where(Evidence.investigation_id == inv).order_by(Evidence.id)))
    evidence_by_id = {item.id: item for item in evidence}
    correlations = list(db.scalars(select(Correlation).where(Correlation.investigation_id == inv).order_by(Correlation.id)))
    timeline = list(
        db.scalars(select(TimelineEvent).where(TimelineEvent.investigation_id == inv).order_by(TimelineEvent.occurred_at, TimelineEvent.id))
    )
    nodes, edges = build_graph(db, investigation)

    def subject(evidence_id: int) -> tuple[str, int]:
        column, subject_id = evidence_by_id[evidence_id].subject
        return SUBJECT_TYPES[column], subject_id

    snapshot: dict[str, Any] = {
        "format": REPORT_FORMAT,
        "version": REPORT_VERSION,
        "report_id": report_id,
        "exported_at": iso(generated_at),
        "notice": METHODOLOGY,
        "similarity_note": SIMILARITY_NOTE,
        "investigation": {
            "id": investigation.id,
            "name": investigation.name,
            "description": investigation.description,
            "status": investigation.status.value,
            "created_at": iso(investigation.created_at),
            "updated_at": iso(investigation.updated_at),
            "completed_at": iso(investigation.completed_at),
        },
        "inputs": [
            {
                "id": item.id, "input_type": item.input_type.value, "value": item.input_value, "status": item.status.value,
                "image_id": item.image_id, "created_at": iso(item.created_at), "processed_at": iso(item.processed_at),
            }
            for item in inputs
        ],
        "sources": [
            {"id": s.id, "name": s.name, "source_type": s.source_type.value, "base_url": s.base_url}
            for s in sorted(sources.values(), key=lambda s: s.id)
        ],
        "profiles": [
            {
                "id": p.id, "source_id": s.id, "source": s.name, "connector": p.connector,
                "platform": known_platform(p.connector) if p.connector else s.name, "username": p.username,
                "display_name": p.display_name, "profile_url": p.profile_url, "bio": p.bio, "avatar_url": p.avatar_url,
                "public_metadata": dict(p.metadata_ or {}), "input_id": p.input_id, "searched_username": usernames.get(p.input_id),
                "discovered_at": iso(p.discovered_at), "last_seen_at": iso(p.last_seen_at),
            }
            for p, s in profile_rows
        ],
        "images": [
            {
                "id": i.id, "file_name": i.file_name, "sha256": i.sha256, "mime_type": i.mime_type, "width": i.width,
                "height": i.height, "file_size": i.file_size, "source_type": i.source_type.value, "status": i.status.value,
                "processing_error": i.processing_error, "processed_at": iso(i.processed_at), "created_at": iso(i.created_at),
                "face_count": face_counts.get(i.id, 0),
            }
            for i in images
        ],
        "faces": [
            {
                "id": f.id, "image_id": f.image_id, "image_file_name": image_names[f.image_id], "face_number": f.face_index + 1,
                "face_index": f.face_index, "x": f.x, "y": f.y, "width": f.width, "height": f.height,
                "quality_score": f.quality_score, "created_at": iso(f.created_at),
            }
            for f in faces
        ],
        # Metadata only: vectors are derived data and are never exported.
        "embeddings": [
            {
                "id": e.id, "face_id": e.face_id, "model_name": e.model_name, "model_version": e.model_version,
                "dimension": e.dimension, "status": e.status.value, "processing_error": e.processing_error,
                "created_at": iso(e.created_at), "updated_at": iso(e.updated_at),
            }
            for e in embeddings
        ],
        "similarity_results": [
            {
                "id": r.id, "query_face_id": r.reference_face_id, "matched_face_id": r.candidate_face_id,
                "score": r.similarity_score, "distance": r.distance, "model": r.model_name, "created_at": iso(r.created_at),
            }
            for r in similarity
        ],
        "evidence": [
            {
                "id": e.id, "evidence_type": e.evidence_type.value, "status": e.status.value, "reviewed_at": iso(e.reviewed_at),
                "entity_type": SUBJECT_TYPES[e.subject[0]], "entity_id": e.subject[1], "title": e.title,
                "description": e.description, "url": e.url, "sha256": e.sha256,
                "source": sources[e.source_id].name if e.source_id in sources else None, "details": dict(e.details or {}),
                "observed_at": iso(e.observed_at), "created_at": iso(e.created_at), "updated_at": iso(e.updated_at),
            }
            for e in evidence
        ],
        "correlations": [
            {
                "id": c.id, "correlation_type": c.correlation_type.value, "evidence_a_id": c.evidence_a_id,
                "evidence_b_id": c.evidence_b_id, "record_a_type": subject(c.evidence_a_id)[0], "record_a_id": subject(c.evidence_a_id)[1],
                "record_b_type": subject(c.evidence_b_id)[0], "record_b_id": subject(c.evidence_b_id)[1],
                "record_a": evidence_by_id[c.evidence_a_id].title, "record_b": evidence_by_id[c.evidence_b_id].title,
                "strength": c.strength, "weak": c.correlation_type is CorrelationType.SHARED_ATTRIBUTE and c.strength < WEAK_BELOW,
                "directed": c.correlation_type not in SYMMETRIC_TYPES, "status": c.status.value, "reviewed_at": iso(c.reviewed_at),
                "explanation": c.explanation, "details": dict(c.details or {}), "notice": VERIFICATION_NOTICE,
                "created_at": iso(c.created_at), "updated_at": iso(c.updated_at),
            }
            for c in correlations
        ],
        "timeline_events": [
            {
                "id": t.id, "event_type": t.event_type.value, "title": t.title, "description": t.description,
                "occurred_at": iso(t.occurred_at), "entity_type": _entity(t)[0], "entity_id": _entity(t)[1],
                "details": dict(t.details or {}), "created_at": iso(t.created_at),
            }
            for t in timeline
        ],
        "graph": {
            "nodes": [{"id": n.id, "node_type": n.node_type, "label": n.label, "data": n.data} for n in nodes],
            "edges": [
                {"id": e.id, "source": e.source, "target": e.target, "edge_type": e.edge_type, "label": e.label,
                 "strength": e.strength, "review_status": e.review_status, "data": e.data}
                for e in edges
            ],  # fmt: skip
        },
    }  # fmt: skip
    snapshot["graph_summary"] = {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes_by_type": dict(sorted(Counter(n.node_type for n in nodes).items())),
        "edges_by_type": dict(sorted(Counter(e.edge_type for e in edges).items())),
    }
    snapshot["counts"] = {
        "inputs": len(inputs),
        "username_inputs": sum(1 for item in inputs if item.input_type.value == "USERNAME"),
        "sources": len(sources),
        "profiles": len(profile_rows),
        "images": len(images),
        "faces": len(faces),
        "embeddings": len(embeddings),
        "similarity_results": len(similarity),
        "evidence": len(evidence),
        "correlations": len(correlations),
        "timeline_events": len(timeline),
        "graph_nodes": len(nodes),
        "graph_edges": len(edges),
    }
    return snapshot
