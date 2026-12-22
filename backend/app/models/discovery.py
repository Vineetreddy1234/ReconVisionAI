from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, enum_column
from app.osint.models import CheckOutcome, FailureReason

if TYPE_CHECKING:
    from app.models.investigation import InvestigationInput


class DiscoveryCheck(Base):
    """Latest outcome of one connector for one username (replaced on every discovery run).

    Keeps partial failures visible after a reload: "GitHub found it, GitLab has no such user,
    Reddit was rate limited" rather than a single pass/fail for the whole investigation.
    """

    __tablename__ = "discovery_checks"
    __table_args__ = (UniqueConstraint("input_id", "connector"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    input_id: Mapped[int] = mapped_column(ForeignKey("investigation_inputs.id", ondelete="CASCADE"))
    connector: Mapped[str] = mapped_column(String(50))
    outcome: Mapped[CheckOutcome] = mapped_column(enum_column(CheckOutcome, "check_outcome"))
    failure_reason: Mapped[FailureReason | None] = mapped_column(enum_column(FailureReason, "failure_reason"))
    duration_ms: Mapped[int] = mapped_column(Integer)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    input: Mapped["InvestigationInput"] = relationship()
