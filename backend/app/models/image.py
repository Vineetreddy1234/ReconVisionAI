from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, enum_column

if TYPE_CHECKING:
    from app.models.face import Face
    from app.models.investigation import Investigation


class ImageStatus(StrEnum):
    PENDING = "PENDING"  # stored, not yet analysed
    PROCESSING = "PROCESSING"  # face detection running
    READY = "READY"  # analysed; zero or more faces recorded
    FAILED = "FAILED"  # analysis failed; processing_error holds a safe, user-facing reason


class ImageSourceType(StrEnum):
    UPLOADED = "UPLOADED"
    AUTHORIZED_DATASET = "AUTHORIZED_DATASET"
    EXPORTED_EVIDENCE = "EXPORTED_EVIDENCE"


class Image(CreatedAtMixin, Base):
    """Metadata for an image file. The bytes stay in managed storage on disk, never in SQLite."""

    __tablename__ = "images"
    __table_args__ = (
        UniqueConstraint("investigation_id", "sha256"),
        # Only shared authorized-dataset images may exist outside an investigation.
        CheckConstraint(
            "investigation_id IS NOT NULL OR source_type = 'AUTHORIZED_DATASET'", name="owned_unless_dataset"
        ),
        CheckConstraint("length(sha256) = 64", name="sha256_length"),
        CheckConstraint("file_size >= 0", name="file_size_non_negative"),
        CheckConstraint("width IS NULL OR width > 0", name="width_positive"),
        CheckConstraint("height IS NULL OR height > 0", name="height_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int | None] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"), index=True
    )
    file_name: Mapped[str] = mapped_column(String(255))
    # Relative to the managed storage root; internal only, never returned by the API.
    file_path: Mapped[str] = mapped_column(String(1000))
    mime_type: Mapped[str] = mapped_column(String(100))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    file_size: Mapped[int] = mapped_column(Integer)
    source_type: Mapped[ImageSourceType] = mapped_column(enum_column(ImageSourceType, "image_source_type"))
    status: Mapped[ImageStatus] = mapped_column(
        enum_column(ImageStatus, "image_status"), default=ImageStatus.PENDING, server_default=ImageStatus.PENDING.value
    )
    processing_error: Mapped[str | None] = mapped_column(String(300))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    investigation: Mapped["Investigation | None"] = relationship(back_populates="images")
    faces: Mapped[list["Face"]] = relationship(
        back_populates="image", cascade="all, delete-orphan", passive_deletes=True, order_by="Face.face_index"
    )
