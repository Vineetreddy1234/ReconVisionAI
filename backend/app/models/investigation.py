from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.models.correlation import Correlation
    from app.models.evidence import Evidence
    from app.models.image import Image
    from app.models.profile import Profile
    from app.models.report import Report
    from app.models.similarity import SimilarityResult
    from app.models.timeline import TimelineEvent
    from app.models.user import User


class InvestigationStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"


class InputType(StrEnum):
    USERNAME = "USERNAME"
    IMAGE = "IMAGE"


class InputStatus(StrEnum):
    PENDING = "PENDING"  # stored, not yet processed
    READY = "READY"  # validated; ready for (or already through) OSINT discovery
    FAILED = "FAILED"  # the last discovery run got no usable answer from any source; retry is possible


# Children are owned by the investigation: deleting it deletes them (ORM cascade + ON DELETE CASCADE).
_OWNED = {"back_populates": "investigation", "cascade": "all, delete-orphan", "passive_deletes": True}


class Investigation(TimestampMixin, Base):
    __tablename__ = "investigations"
    __table_args__ = (Index("ix_investigations_owner_status", "owner_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[InvestigationStatus] = mapped_column(
        enum_column(InvestigationStatus, "investigation_status"),
        default=InvestigationStatus.DRAFT,
        server_default=InvestigationStatus.DRAFT.value,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped["User"] = relationship(back_populates="investigations")
    inputs: Mapped[list["InvestigationInput"]] = relationship(**_OWNED)
    profiles: Mapped[list["Profile"]] = relationship(**_OWNED)
    images: Mapped[list["Image"]] = relationship(**_OWNED)
    similarity_results: Mapped[list["SimilarityResult"]] = relationship(**_OWNED)
    evidence: Mapped[list["Evidence"]] = relationship(**_OWNED)
    correlations: Mapped[list["Correlation"]] = relationship(**_OWNED)
    timeline_events: Mapped[list["TimelineEvent"]] = relationship(**_OWNED)
    reports: Mapped[list["Report"]] = relationship(**_OWNED)

    def __repr__(self) -> str:
        return f"<Investigation id={self.id} status={self.status}>"


class InvestigationInput(CreatedAtMixin, Base):
    """What the investigator supplied: a username, or a reference to an uploaded image record."""

    __tablename__ = "investigation_inputs"
    __table_args__ = (
        CheckConstraint("input_type != 'IMAGE' OR image_id IS NOT NULL", name="image_input_has_image"),
        # Usernames are stored in canonical (lower-case) form, so this makes duplicates case-insensitive.
        Index(
            "uq_investigation_inputs_username",
            "investigation_id",
            "input_value",
            unique=True,
            sqlite_where=text("input_type = 'USERNAME'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    input_type: Mapped[InputType] = mapped_column(enum_column(InputType, "input_type"))
    # USERNAME: the canonical username. IMAGE: the original file name (bytes live in managed storage).
    input_value: Mapped[str] = mapped_column(String(500))
    status: Mapped[InputStatus] = mapped_column(
        enum_column(InputStatus, "input_status"), default=InputStatus.PENDING, server_default=InputStatus.PENDING.value
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id", ondelete="CASCADE"))
    metadata_: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)

    investigation: Mapped[Investigation] = relationship(back_populates="inputs")
    image: Mapped["Image | None"] = relationship()
