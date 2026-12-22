from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.models.embedding import Embedding
    from app.models.image import Image


class Face(CreatedAtMixin, Base):
    """One detected face inside an image: a pixel bounding box plus detector quality."""

    __tablename__ = "faces"
    __table_args__ = (
        UniqueConstraint("image_id", "face_index"),
        CheckConstraint("face_index >= 0", name="face_index_non_negative"),
        CheckConstraint("x >= 0 AND y >= 0", name="origin_non_negative"),
        CheckConstraint("width > 0 AND height > 0", name="size_positive"),
        CheckConstraint("quality_score IS NULL OR (quality_score BETWEEN 0 AND 1)", name="quality_score_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    image_id: Mapped[int] = mapped_column(ForeignKey("images.id", ondelete="CASCADE"), index=True)
    face_index: Mapped[int] = mapped_column(Integer)
    x: Mapped[int] = mapped_column(Integer)
    y: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    quality_score: Mapped[float | None] = mapped_column(Float)

    image: Mapped["Image"] = relationship(back_populates="faces")
    embeddings: Mapped[list["Embedding"]] = relationship(
        back_populates="face", cascade="all, delete-orphan", passive_deletes=True
    )
