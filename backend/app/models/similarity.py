from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.models.face import Face
    from app.models.investigation import Investigation


class SimilarityResult(CreatedAtMixin, Base):
    """A visual-similarity computation between two faces. A lead for human review, never an identity match."""

    __tablename__ = "similarity_results"
    __table_args__ = (
        CheckConstraint("reference_face_id != candidate_face_id", name="distinct_faces"),
        # Cosine similarity range; models reporting [0, 1] fit inside it.
        CheckConstraint("similarity_score BETWEEN -1 AND 1", name="similarity_score_range"),
        CheckConstraint("distance IS NULL OR distance >= 0", name="distance_non_negative"),
        Index("ix_similarity_results_investigation_score", "investigation_id", "similarity_score"),
        # One stored result per query face, candidate and model: repeat searches replace, never duplicate.
        UniqueConstraint("investigation_id", "reference_face_id", "candidate_face_id", "model_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"))
    reference_face_id: Mapped[int] = mapped_column(ForeignKey("faces.id", ondelete="CASCADE"), index=True)
    candidate_face_id: Mapped[int] = mapped_column(ForeignKey("faces.id", ondelete="CASCADE"), index=True)
    similarity_score: Mapped[float] = mapped_column(Float)
    distance: Mapped[float | None] = mapped_column(Float)
    model_name: Mapped[str] = mapped_column(String(100))

    investigation: Mapped["Investigation"] = relationship(back_populates="similarity_results")
    reference_face: Mapped["Face"] = relationship(foreign_keys=[reference_face_id])
    candidate_face: Mapped["Face"] = relationship(foreign_keys=[candidate_face_id])
