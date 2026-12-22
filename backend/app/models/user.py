from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.investigation import Investigation


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # Only a salted hash is ever stored; hashing itself arrives with authentication (Phase 3).
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(120))
    # Required at sign-up since the two-step form; nullable because older accounts predate them.
    first_name: Mapped[str | None] = mapped_column(String(60))
    last_name: Mapped[str | None] = mapped_column(String(60))
    # Unique index, not a constraint: SQLite adds it without rebuilding the referenced users table.
    username: Mapped[str | None] = mapped_column(String(30), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    # No delete cascade: investigations (and their evidence) must not vanish with an account.
    investigations: Mapped[list["Investigation"]] = relationship(back_populates="owner")

    def __repr__(self) -> str:
        return f"<User id={self.id}>"
