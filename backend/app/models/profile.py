from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, LargeBinary, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from app.models.investigation import Investigation
    from app.models.source import Source


class Profile(CreatedAtMixin, Base):
    """A potential public profile found by an OSINT connector: a username match, not an identity claim.

    Provenance: `source_id` + `connector` (where/which connector), `input_id` (which searched username),
    `profile_url` (the public URL supporting it), `discovered_at`/`last_seen_at` (when).
    """

    __tablename__ = "profiles"
    # One row per public profile per investigation; repeat discoveries update it instead of duplicating.
    __table_args__ = (UniqueConstraint("investigation_id", "profile_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), index=True)
    # Nullable only for rows that predate Phase 5; discovery always sets both.
    input_id: Mapped[int | None] = mapped_column(
        ForeignKey("investigation_inputs.id", ondelete="CASCADE"), index=True
    )
    connector: Mapped[str | None] = mapped_column(String(50))
    username: Mapped[str] = mapped_column(String(255), index=True)
    display_name: Mapped[str | None] = mapped_column(String(255))
    profile_url: Mapped[str] = mapped_column(String(1000))
    bio: Mapped[str | None] = mapped_column(Text)
    avatar_url: Mapped[str | None] = mapped_column(String(1000))
    # Profile photo, checked at discovery for face matching (the photo itself is not kept):
    # FACE (photo_vector holds its face embedding, model photo_model), NO_FACE, or UNAVAILABLE.
    photo_status: Mapped[str | None] = mapped_column(String(20))
    photo_vector: Mapped[bytes | None] = mapped_column(LargeBinary)
    photo_model: Mapped[str | None] = mapped_column(String(100))
    # "Same picture" fingerprint of the photo (app/cv/picture_hash.py); set even when it has no face.
    photo_hash: Mapped[str | None] = mapped_column(String(32))
    metadata_: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    investigation: Mapped["Investigation"] = relationship(back_populates="profiles")
    source: Mapped["Source"] = relationship(back_populates="profiles")
