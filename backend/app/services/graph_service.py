"""Investigation graph: a read-only projection of one investigation's stored records.

Every node is a stored row (stable id "<type>:<db id>"); every edge is a stored foreign-key
relationship or a stored Phase 8 correlation. Nothing is inferred, nothing is written, no network.
One query per record kind (no N+1). Embedding vectors, file paths and storage details never appear.
"""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Correlation,
    CorrelationType,
    Evidence,
    Face,
    Image,
    Investigation,
    InvestigationInput,
    Profile,
    SimilarityResult,
    Source,
    User,
)
from app.osint.registry import known_platform
from app.services.investigation_service import get_owned_investigation
from app.services.timeline_service import CORRELATION_LABELS

NODE_TYPES = ("source", "input", "profile", "image", "face", "similarity", "evidence", "correlation")
# Evidence subject column -> node type of the record it references.
SUBJECT_NODE = {"input_id": "input", "profile_id": "profile", "image_id": "image", "face_id": "face", "similarity_result_id": "similarity"}
WEAK_BELOW = 0.8  # Phase 8: a display-name-only shared attribute (0.4) is a weak signal


@dataclass
class Node:
    id: str
    node_type: str
    label: str
    data: dict[str, Any]


@dataclass
class Edge:
    source: str
    target: str
    edge_type: str
    label: str | None = None
    strength: float | None = None
    review_status: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    key: str | None = None  # overrides the default id (e.g. one edge per correlation)

    @property
    def id(self) -> str:
        return self.key or f"{self.edge_type}:{self.source}->{self.target}"


def _face_label(face: Face, file_name: str) -> str:
    return f"Face {face.face_index + 1} · {file_name}"


def build_graph(db: Session, investigation: Investigation) -> tuple[list[Node], list[Edge]]:
    inv = investigation.id
    nodes: list[Node] = []
    edges: list[Edge] = []

    inputs = list(db.scalars(select(InvestigationInput).where(InvestigationInput.investigation_id == inv)))
    for item in inputs:
        nodes.append(Node(f"input:{item.id}", "input", item.input_value,
                          {"input_type": item.input_type.value, "value": item.input_value, "status": item.status.value}))  # fmt: skip
        if item.image_id is not None:
            edges.append(Edge(f"input:{item.id}", f"image:{item.image_id}", "references", "image input"))

    sources: dict[int, tuple[Source, set[str]]] = {}
    for profile, source in db.execute(select(Profile, Source).join(Source, Profile.source_id == Source.id).where(Profile.investigation_id == inv)):
        platform = known_platform(profile.connector) if profile.connector else source.name
        node_id = f"profile:{profile.id}"
        nodes.append(Node(node_id, "profile", f"{platform}: {profile.username}", {
            "platform": platform, "username": profile.username, "display_name": profile.display_name,
            "url": profile.profile_url, "source": source.name, "connector": profile.connector,
        }))  # fmt: skip
        sources.setdefault(source.id, (source, set()))[1].add(profile.connector or source.name)
        edges.append(Edge(f"source:{source.id}", node_id, "found_on", "found on"))
        if profile.input_id is not None:
            edges.append(Edge(f"input:{profile.input_id}", node_id, "discovered_for", "username match"))
    for source, connectors in sources.values():
        nodes.append(Node(f"source:{source.id}", "source", source.name,
                          {"name": source.name, "source_type": source.source_type.value, "connectors": sorted(connectors)}))  # fmt: skip

    images = {image.id: image for image in db.scalars(select(Image).where(Image.investigation_id == inv))}
    faces = {face.id: face for face in db.scalars(select(Face).where(Face.image_id.in_(images)))} if images else {}
    face_counts: dict[int, int] = {}
    for face in faces.values():
        face_counts[face.image_id] = face_counts.get(face.image_id, 0) + 1
    for image in images.values():
        nodes.append(Node(f"image:{image.id}", "image", image.file_name, {
            "file_name": image.file_name, "status": image.status.value, "face_count": face_counts.get(image.id, 0),
            "width": image.width, "height": image.height,
        }))  # fmt: skip
    for face in faces.values():
        file_name = images[face.image_id].file_name
        nodes.append(Node(f"face:{face.id}", "face", _face_label(face, file_name), {
            "face_number": face.face_index + 1, "image_id": face.image_id, "image_file_name": file_name,
            "quality_score": face.quality_score, "box": f"{face.width}x{face.height} px at ({face.x}, {face.y})",
        }))  # fmt: skip
        edges.append(Edge(f"image:{face.image_id}", f"face:{face.id}", "contains", "detected face"))

    for result in db.scalars(select(SimilarityResult).where(SimilarityResult.investigation_id == inv)):
        query, candidate = faces.get(result.reference_face_id), faces.get(result.candidate_face_id)
        if query is None or candidate is None:
            continue
        node_id = f"similarity:{result.id}"
        nodes.append(Node(node_id, "similarity", f"Similarity {result.similarity_score:.2f}", {
            "similarity_score": round(result.similarity_score, 4), "model": result.model_name,
            "target_face": _face_label(query, images[query.image_id].file_name),
            "matched_face": _face_label(candidate, images[candidate.image_id].file_name),
        }))  # fmt: skip
        edges.append(Edge(f"face:{query.id}", node_id, "query", "search"))
        edges.append(Edge(node_id, f"face:{candidate.id}", "candidate", "matched face", strength=round(result.similarity_score, 4)))

    evidence: dict[int, Evidence] = {}
    for item in db.scalars(select(Evidence).where(Evidence.investigation_id == inv)):
        evidence[item.id] = item
        node_id = f"evidence:{item.id}"
        nodes.append(Node(node_id, "evidence", item.title, {
            "evidence_type": item.evidence_type.value, "status": item.status.value, "title": item.title,
            "description": item.description, "url": item.url, "observed_at": item.observed_at.isoformat(),
        }))  # fmt: skip
        column, subject_id = item.subject
        edges.append(Edge(node_id, f"{SUBJECT_NODE[column]}:{subject_id}", "evidence_of", "evidence of"))

    for item in db.scalars(select(Correlation).where(Correlation.investigation_id == inv)):
        label = CORRELATION_LABELS[item.correlation_type]
        weak = item.correlation_type is CorrelationType.SHARED_ATTRIBUTE and item.strength < WEAK_BELOW
        node_id = f"correlation:{item.id}"
        data = {
            "correlation_type": item.correlation_type.value, "strength": item.strength, "status": item.status.value,
            "weak": weak, "explanation": item.explanation, "notice": "Potential correlation · Requires human verification",
        }
        if "similarity_score" in (item.details or {}):
            data["similarity_score"] = item.details["similarity_score"]  # type: ignore[index]
        nodes.append(Node(node_id, "correlation", f"{label} {item.strength:.2f}{' (weak)' if weak else ''}", data))
        for end in (item.evidence_a_id, item.evidence_b_id):
            edges.append(Edge(node_id, f"evidence:{end}", "correlates", "links"))
        a, b = evidence[item.evidence_a_id].subject, evidence[item.evidence_b_id].subject
        edges.append(Edge(
            f"{SUBJECT_NODE[a[0]]}:{a[1]}", f"{SUBJECT_NODE[b[0]]}:{b[1]}", "correlation",
            f"{label} {item.strength:.2f}{' · weak' if weak else ''}", strength=item.strength, review_status=item.status.value,
            data={"correlation_id": item.id, "correlation_type": item.correlation_type.value, "weak": weak,
                  "directed": item.correlation_type in (CorrelationType.USERNAME_MATCH, CorrelationType.PROFILE_LINK)},
            key=f"correlation-edge:{item.id}",
        ))  # fmt: skip

    order = {node_type: index for index, node_type in enumerate(NODE_TYPES)}
    nodes.sort(key=lambda n: (order[n.node_type], int(n.id.split(":")[1])))
    edges.sort(key=lambda e: e.id)
    return nodes, edges


def get_graph(db: Session, owner: User, investigation_id: int, node_types: list[str] | None = None) -> tuple[Investigation, list[Node], list[Edge]]:
    """The owner's graph, optionally limited to some node types (edges are kept only between kept nodes)."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    nodes, edges = build_graph(db, investigation)
    if node_types:
        nodes = [node for node in nodes if node.node_type in node_types]
    kept = {node.id for node in nodes}  # also guarantees no edge points at a node that is not returned
    return investigation, nodes, [edge for edge in edges if edge.source in kept and edge.target in kept]
