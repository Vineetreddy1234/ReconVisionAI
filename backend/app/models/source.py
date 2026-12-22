from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, enum_column

if TYPE_CHECKING:
    from app.models.evidence import Evidence
    from app.models.profile import Profile


class SourceType(StrEnum):
    CODE_HOSTING = "CODE_HOSTING"
    SOCIAL_MEDIA = "SOCIAL_MEDIA"
    FORUM = "FORUM"
    WEBSITE = "WEBSITE"
    OTHER = "OTHER"


class Source(TimestampMixin, Base):
    """A public information source that future OSINT connectors reference (reference data, seeded)."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    source_type: Mapped[SourceType] = mapped_column(enum_column(SourceType, "source_type"))
    base_url: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    profiles: Mapped[list["Profile"]] = relationship(back_populates="source")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="source")

    def __repr__(self) -> str:
        return f"<Source id={self.id} name={self.name!r}>"
