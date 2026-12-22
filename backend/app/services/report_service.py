"""Report lifecycle: create (synchronous generation), list, get, file lookup, delete.

Generation reads one snapshot of the investigation (report_data_service) and renders it. The only
writes are the report row and its file in private storage (<storage>/reports/inv-<id>/<uuid>.<ext>).
It never runs discovery, CV, similarity, correlation processing or timeline sync, and never changes
investigation data. Exports are reads, so they are allowed on COMPLETED and ARCHIVED investigations.
"""

import hashlib
import logging
import re
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cv.storage import ImageStorage
from app.db.base import utc_now
from app.models import Image, Investigation, Report, ReportStatus, ReportType, User
from app.services.errors import NotFoundError
from app.services.export_service import render_csv_zip, render_json, render_xlsx
from app.services.investigation_service import get_owned_investigation
from app.services.pdf_report_service import render_pdf
from app.services.report_data_service import build_snapshot

logger = logging.getLogger("app.reports")

FORMATS: dict[ReportType, tuple[str, str, str]] = {  # extension, MIME type, download-name suffix
    ReportType.PDF: ("pdf", "application/pdf", ".pdf"),
    ReportType.JSON: ("json", "application/json", ".json"),
    ReportType.XLSX: ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    ReportType.CSV: ("zip", "application/zip", "_CSV.zip"),
}
FAILED_MESSAGE = "Report generation failed. Please try again; if it keeps failing, check the server log."


def download_name(investigation_name: str, report_type: ReportType) -> str:
    """ASCII-only, no separators/control characters/dots-first: safe in a path and in Content-Disposition."""
    safe = re.sub(r"[^A-Za-z0-9-]+", "_", investigation_name).strip("_")[:60] or "Untitled"
    return f"ReconVision_Investigation_{safe}{FORMATS[report_type][2]}"


def _image_loader(db: Session, investigation_id: int, storage: ImageStorage):  # noqa: ANN202
    paths = dict(db.execute(select(Image.id, Image.file_path).where(Image.investigation_id == investigation_id)).all())

    def load(image_id: int) -> bytes | None:
        try:
            return storage.read(paths[image_id])
        except (KeyError, OSError, ValueError):
            return None  # missing or moved file: the PDF shows "preview unavailable"

    return load


def create_report(db: Session, owner: User, investigation_id: int, report_type: ReportType, storage: ImageStorage) -> Report:
    investigation = get_owned_investigation(db, owner, investigation_id)
    report = Report(investigation_id=investigation.id, report_type=report_type, status=ReportStatus.GENERATING)
    db.add(report)
    db.commit()

    started = time.perf_counter()
    relative: str | None = None
    try:
        generated_at = utc_now()
        snapshot = build_snapshot(db, investigation, report.id, generated_at)  # one read of the stored state
        if report_type is ReportType.PDF:
            data = render_pdf(snapshot, _image_loader(db, investigation.id, storage))
        elif report_type is ReportType.JSON:
            data = render_json(snapshot)
        elif report_type is ReportType.XLSX:
            data = render_xlsx(snapshot)
        else:
            data = render_csv_zip(snapshot)
        db.rollback()  # end the read transaction; nothing was changed
        relative = storage.save(data, f"inv-{investigation.id}", FORMATS[report_type][0], area="reports")
        report.file_path, report.file_size, report.sha256 = relative, len(data), hashlib.sha256(data).hexdigest()
        report.generated_at, report.status, report.error_message = generated_at, ReportStatus.COMPLETED, None
        db.commit()
    except Exception as exc:
        db.rollback()
        if relative:
            storage.delete(relative)
        # Error type and ids only: messages can contain storage paths or stored values. Traceback at DEBUG.
        logger.error("report_failed report=%s investigation=%s type=%s error=%s", report.id, investigation.id, report_type.value, type(exc).__name__)
        logger.debug("report_failed traceback", exc_info=True)
        report = db.get(Report, report.id)  # type: ignore[assignment]
        report.status, report.error_message, report.file_path = ReportStatus.FAILED, FAILED_MESSAGE, None
        db.commit()
        return report
    logger.info(
        "report_generated report=%s investigation=%s type=%s bytes=%s ms=%.0f",
        report.id, investigation.id, report_type.value, report.file_size, (time.perf_counter() - started) * 1000,
    )  # fmt: skip
    return report


def list_reports(db: Session, owner: User, investigation_id: int) -> tuple[Investigation, list[Report]]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    reports = db.scalars(select(Report).where(Report.investigation_id == investigation.id).order_by(Report.id.desc()))
    return investigation, list(reports)


def get_report(db: Session, owner: User, investigation_id: int, report_id: int) -> tuple[Investigation, Report]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    report = db.scalar(select(Report).where(Report.id == report_id, Report.investigation_id == investigation.id))
    if report is None:
        raise NotFoundError("Report not found")
    return investigation, report


def report_file(db: Session, owner: User, investigation_id: int, report_id: int, storage: ImageStorage) -> tuple[Investigation, Report, Path]:
    investigation, report = get_report(db, owner, investigation_id, report_id)
    if report.status is not ReportStatus.COMPLETED or not report.file_path:
        raise NotFoundError("Report file not available")
    try:
        path = storage.path(report.file_path)  # re-checked to stay inside the storage root
    except ValueError:
        raise NotFoundError("Report file not available") from None
    if not path.is_file():
        raise NotFoundError("Report file not available")
    return investigation, report, path


def delete_report(db: Session, owner: User, investigation_id: int, report_id: int, storage: ImageStorage) -> None:
    """Deletes the report row and its file only; the investigation's data is untouched."""
    _, report = get_report(db, owner, investigation_id, report_id)
    relative = report.file_path
    db.delete(report)
    db.commit()
    if relative:
        storage.delete(relative)  # after commit: a failed commit never loses the file
