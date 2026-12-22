from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import TimelineEventType
from app.schemas.common import UtcDatetime

NodeType = Literal["source", "input", "profile", "image", "face", "similarity", "evidence", "correlation"]
EntityType = Literal["INPUT", "PROFILE", "IMAGE", "FACE", "SIMILARITY_RESULT", "EVIDENCE", "CORRELATION"]
NOTICE = "Graph relationships and similarity results are investigative leads derived from stored data. They do not establish identity and require human verification."


class GraphNode(BaseModel):
    id: str = Field(description='Stable "<node_type>:<database id>"')
    node_type: NodeType
    label: str
    data: dict[str, Any]


class GraphEdge(BaseModel):
    id: str = Field(description="Stable, derived from the relationship")
    source: str
    target: str
    edge_type: Literal["references", "found_on", "discovered_for", "contains", "query", "candidate", "evidence_of", "correlates", "correlation"]
    label: str | None
    strength: float | None = Field(description="Stored correlation strength or similarity score; not a probability of identity")
    review_status: str | None
    data: dict[str, Any]


class InvestigationGraphResponse(BaseModel):
    investigation_id: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    node_count: int
    edge_count: int
    notice: str = NOTICE


class TimelineEventResponse(BaseModel):
    id: int
    event_type: TimelineEventType
    title: str
    description: str | None
    occurred_at: UtcDatetime
    entity_type: EntityType | None
    entity_id: int | None
    details: dict[str, Any]


class TimelineResponse(BaseModel):
    items: list[TimelineEventResponse]
    total: int
    page: int
    page_size: int


class TimelineSyncResponse(BaseModel):
    investigation_id: int
    created: int
    existing: int
    total: int
