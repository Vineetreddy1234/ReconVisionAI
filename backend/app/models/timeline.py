from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, enum_column

if TYPE_CHECKING:
    from app.models.investigation import Investigation


class TimelineEventType(StrEnum):
    INVESTIGATION_CREATED = "INVESTIGATION_CREATED"
    USERNAME_ADDED = "USERNAME_ADDED"
    INPUT_PROCESSED = "INPUT_PROCESSED"
    PROFILE_DISCOVERED = "PROFILE_DISCOVERED"
    IMAGE_UPLOADED = "IMAGE_UPLOADED"
    IMAGE_PROCESSED = "IMAGE_PROCESSED"
    FACE_DETECTED = "FACE_DETECTED"
    EMBEDDING_GENERATED = "EMBEDDING_GENERATED"
    SIMILARITY_SEARCHED = "SIMILARITY_SEARCHED"
    SIMILARITY_RESULT_CREATED = "SIMILARITY_RESULT_CREATED"
    EVIDENCE_CREATED = "EVIDENCE_CREATED"
    EVIDENCE_REVIEWED = "EVIDENCE_REVIEWED"
    CORRELATION_CREATED = "CORRELATION_CREATED"
    CORRELATION_REVIEWED = "CORRELATION_REVIEWED"


# The record an event is about: one nullable FK per kind (at most one set), each ON DELETE CASCADE,
# so an event can never point at a missing record. INVESTIGATION_CREATED references none.
ENTITY_COLUMNS = {
    "INPUT": ("input_id", "investigation_inputs"),
    "PROFILE": ("profile_id", "profiles"),
    "IMAGE": ("image_id", "images"),
    "FACE": ("face_id", "faces"),
    "SIMILARITY_RESULT": ("similarity_result_id", "similarity_results"),
    "EVIDENCE": ("evidence_id", "evidence"),
    "CORRELATION": ("correlation_id", "correlations"),
}


def _entity_fk(table: str) -> Mapped[int | None]:
    return mapped_column(ForeignKey(f"{table}.id", ondelete="CASCADE"))


class TimelineEvent(CreatedAtMixin, Base):
    """Something that happened in an investigation, derived from a real record and its own timestamp.

    `event_key` is unique per investigation (e.g. "PROFILE_DISCOVERED:profile:12"), which makes
    synchronization idempotent. Review events include the resulting status and review time in the key.
    """

    __tablename__ = "timeline_events"
    __table_args__ = (
        UniqueConstraint("investigation_id", "event_key"),
        CheckConstraint(
            " + ".join(f"({column} IS NOT NULL)" for column, _ in ENTITY_COLUMNS.values()) + " <= 1",
            name="at_most_one_entity",
        ),
        Index("ix_timeline_events_investigation_time", "investigation_id", "occurred_at", "id"),
        Index("ix_timeline_events_investigation_type", "investigation_id", "event_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"))
    event_type: Mapped[TimelineEventType] = mapped_column(enum_column(TimelineEventType, "timeline_event_type"))
    event_key: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    input_id: Mapped[int | None] = _entity_fk("investigation_inputs")
    profile_id: Mapped[int | None] = _entity_fk("profiles")
    image_id: Mapped[int | None] = _entity_fk("images")
    face_id: Mapped[int | None] = _entity_fk("faces")
    similarity_result_id: Mapped[int | None] = _entity_fk("similarity_results")
    evidence_id: Mapped[int | None] = _entity_fk("evidence")
    correlation_id: Mapped[int | None] = _entity_fk("correlations")

    investigation: Mapped["Investigation"] = relationship(back_populates="timeline_events")

    @property
    def entity(self) -> tuple[str, int] | None:
        """(entity type, id) of the referenced record, if any."""
        for entity_type, (column, _) in ENTITY_COLUMNS.items():
            value = getattr(self, column)
            if value is not None:
                return entity_type, value
        return None
