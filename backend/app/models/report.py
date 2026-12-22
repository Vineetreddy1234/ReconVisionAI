from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, enum_column

if TYPE_CHECKING:
    from app.models.investigation import Investigation


class ReportType(StrEnum):
    PDF = "PDF"
    JSON = "JSON"
    CSV = "CSV"  # a ZIP of CSV files
    XLSX = "XLSX"


class ReportStatus(StrEnum):
    PENDING = "PENDING"
    GENERATING = "GENERATING"
    COMPLETED = "COMPLETED"  # the file is ready to download
    FAILED = "FAILED"


class Report(CreatedAtMixin, Base):
    """A generated export of one investigation. The file lives in private storage; only metadata is here."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "status != 'COMPLETED' OR (file_path IS NOT NULL AND generated_at IS NOT NULL)",
            name="completed_has_file",
        ),
        CheckConstraint("sha256 IS NULL OR length(sha256) = 64", name="sha256_length"),
        CheckConstraint("file_size IS NULL OR file_size >= 0", name="file_size_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    report_type: Mapped[ReportType] = mapped_column(enum_column(ReportType, "report_type"))
    # Relative to the managed storage root; set once generation completes. Never returned by the API.
    file_path: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[ReportStatus] = mapped_column(
        enum_column(ReportStatus, "report_status"),
        default=ReportStatus.PENDING,
        server_default=ReportStatus.PENDING.value,
    )
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    file_size: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(String(64))  # of the generated file
    error_message: Mapped[str | None] = mapped_column(String(300))  # safe, user-facing; never a stack trace

    investigation: Mapped["Investigation"] = relationship(back_populates="reports")
