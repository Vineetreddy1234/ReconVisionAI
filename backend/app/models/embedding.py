from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.models.face import Face


class EmbeddingStatus(StrEnum):
    READY = "READY"  # vector stored
    FAILED = "FAILED"  # generation failed; processing_error holds a safe reason; retried on the next run


class Embedding(TimestampMixin, Base):
    """A face embedding: one per (face, model, version).

    `vector` is the L2-normalised embedding as little-endian float32 bytes (dimension x 4 bytes). It is
    derived data: regenerable from the image, never returned by the API, and deleted with its face.
    A missing row for a face means "pending" for that model.
    """

    __tablename__ = "embeddings"
    __table_args__ = (
        UniqueConstraint("face_id", "model_name", "model_version"),
        CheckConstraint("dimension > 0", name="dimension_positive"),
        CheckConstraint(
            "status != 'READY' OR (vector IS NOT NULL AND length(vector) = dimension * 4)", name="ready_has_vector"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    face_id: Mapped[int] = mapped_column(ForeignKey("faces.id", ondelete="CASCADE"), index=True)
    model_name: Mapped[str] = mapped_column(String(100))
    model_version: Mapped[str] = mapped_column(String(50))
    dimension: Mapped[int] = mapped_column(Integer)
    status: Mapped[EmbeddingStatus] = mapped_column(enum_column(EmbeddingStatus, "embedding_status"))
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)
    processing_error: Mapped[str | None] = mapped_column(String(300))

    face: Mapped["Face"] = relationship(back_populates="embeddings")
