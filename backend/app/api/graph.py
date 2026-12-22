from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser, DbSession
from app.models import TimelineEventType
from app.schemas.graph import (
    EntityType,
    GraphEdge,
    GraphNode,
    InvestigationGraphResponse,
    NodeType,
    TimelineEventResponse,
    TimelineResponse,
    TimelineSyncResponse,
)
from app.services import graph_service, timeline_service
from app.schemas.common import MAX_PAGE

router = APIRouter(prefix="/investigations/{investigation_id}", tags=["Graph and timeline"])


@router.get("/graph", response_model=InvestigationGraphResponse)
def get_graph(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    node_types: Annotated[list[NodeType] | None, Query(description="Only these node types (repeat the parameter)")] = None,
) -> InvestigationGraphResponse:
    """Stored records of this investigation as nodes, and their stored relationships (foreign keys and
    Phase 8 correlations) as edges. Read-only; nothing is inferred."""
    investigation, nodes, edges = graph_service.get_graph(db, user, investigation_id, node_types)  # type: ignore[arg-type]
    return InvestigationGraphResponse(
        investigation_id=investigation.id,
        nodes=[GraphNode(id=n.id, node_type=n.node_type, label=n.label, data=n.data) for n in nodes],  # type: ignore[arg-type]
        edges=[
            GraphEdge(id=e.id, source=e.source, target=e.target, edge_type=e.edge_type, label=e.label,  # type: ignore[arg-type]
                      strength=e.strength, review_status=e.review_status, data=e.data)
            for e in edges
        ],  # fmt: skip
        node_count=len(nodes),
        edge_count=len(edges),
    )


@router.get("/timeline", response_model=TimelineResponse)
def get_timeline(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    event_type: Annotated[list[TimelineEventType] | None, Query(description="Repeat for several types")] = None,
    entity_type: EntityType | None = None,
    since: Annotated[datetime | None, Query(alias="from")] = None,
    until: Annotated[datetime | None, Query(alias="to")] = None,
) -> TimelineResponse:
    """Events newest first (ties by id, so pages are stable)."""
    events, total = timeline_service.list_events(db, user, investigation_id, page, page_size, event_type, entity_type, since, until)
    items = []
    for event in events:
        entity = event.entity
        items.append(TimelineEventResponse(
            id=event.id, event_type=event.event_type, title=event.title, description=event.description,
            occurred_at=event.occurred_at, entity_type=entity[0] if entity else None,  # type: ignore[arg-type]
            entity_id=entity[1] if entity else None, details=dict(event.details or {}),
        ))  # fmt: skip
    return TimelineResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/timeline/sync", response_model=TimelineSyncResponse)
def sync_timeline(investigation_id: int, user: CurrentUser, db: DbSession) -> TimelineSyncResponse:
    """Backfill: create the events that existing records support and are not yet recorded. Idempotent;
    uses each record's own timestamp. 409 on COMPLETED/ARCHIVED investigations."""
    result, total = timeline_service.sync_owned(db, user, investigation_id)
    return TimelineSyncResponse(investigation_id=investigation_id, created=result.created, existing=result.existing, total=total)
