from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, DateTime, Float, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, enum_column
from app.models.evidence import ReviewStatus

if TYPE_CHECKING:
    from app.models.evidence import Evidence
    from app.models.investigation import Investigation


class CorrelationType(StrEnum):
    USERNAME_MATCH = "USERNAME_MATCH"  # a searched username and a discovered profile share the normalized username
    VISUAL_SIMILARITY = "VISUAL_SIMILARITY"  # two faces with a stored similarity result at or above the threshold
    SHARED_ATTRIBUTE = "SHARED_ATTRIBUTE"  # two public profiles expose the same public attribute value
    PROFILE_LINK = "PROFILE_LINK"  # a public profile's website URL is another discovered profile's URL


# Relationships without a direction are stored once, with evidence_a_id < evidence_b_id.
SYMMETRIC_TYPES = frozenset({CorrelationType.VISUAL_SIMILARITY, CorrelationType.SHARED_ATTRIBUTE})


class Correlation(TimestampMixin, Base):
    """A deterministic, explainable relationship between two evidence items of one investigation.

    It records an observed relationship (e.g. "same normalized username", "cosine similarity 0.91"),
    never a conclusion that records belong to the same person. `strength` is the strength of the
    computed observation in [0, 1], not a probability of identity.
    """

    __tablename__ = "correlations"
    __table_args__ = (
        CheckConstraint("strength BETWEEN 0 AND 1", name="strength_range"),
        CheckConstraint("evidence_a_id != evidence_b_id", name="distinct_evidence"),
        UniqueConstraint("investigation_id", "correlation_type", "evidence_a_id", "evidence_b_id"),
        Index("ix_correlations_investigation_status", "investigation_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"))
    correlation_type: Mapped[CorrelationType] = mapped_column(enum_column(CorrelationType, "correlation_type"))
    evidence_a_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), index=True)
    evidence_b_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), index=True)
    strength: Mapped[float] = mapped_column(Float)
    explanation: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    status: Mapped[ReviewStatus] = mapped_column(
        enum_column(ReviewStatus, "correlation_status"), default=ReviewStatus.UNREVIEWED, server_default=ReviewStatus.UNREVIEWED.value
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    investigation: Mapped["Investigation"] = relationship(back_populates="correlations")
    evidence_a: Mapped["Evidence"] = relationship(foreign_keys=[evidence_a_id])
    evidence_b: Mapped["Evidence"] = relationship(foreign_keys=[evidence_b_id])
