from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import FileResponse

from app.core.dependencies import CurrentUser, DbSession
from app.cv.storage import ImageStorage, get_image_storage
from app.models import AuditResult, Investigation, Report, ReportStatus, ReportType
from app.schemas.report import ReportCreateRequest, ReportListResponse, ReportResponse
from app.services import report_service
from app.services.report_service import FORMATS, download_name
from app.core.rate_limit import per_user
from app.services import audit_service

router = APIRouter(prefix="/investigations/{investigation_id}/reports", tags=["Reports"])

Storage = Annotated[ImageStorage, Depends(get_image_storage)]


def _response(report: Report, investigation: Investigation) -> ReportResponse:
    return ReportResponse(
        id=report.id,
        investigation_id=report.investigation_id,
        format=report.report_type.value.lower(),  # type: ignore[arg-type]
        status=report.status,
        created_at=report.created_at,
        generated_at=report.generated_at,
        file_size=report.file_size,
        sha256=report.sha256,
        mime_type=FORMATS[report.report_type][1],
        filename=download_name(investigation.name, report.report_type),
        error=report.error_message,
    )


@router.post("", response_model=ReportResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[per_user("report", "reports_per_10_minutes", 600)])
def create_report(
    investigation_id: int, request: ReportCreateRequest, user: CurrentUser, db: DbSession, storage: Storage, http: Request
) -> ReportResponse:
    """Generate a report from the investigation's stored data, synchronously. The response is COMPLETED
    (ready to download) or FAILED with a safe message. Allowed on completed/archived investigations
    (an export is a read). Never runs discovery, image analysis, similarity or correlation processing."""
    report = report_service.create_report(db, user, investigation_id, ReportType(request.format.upper()), storage)
    failed = AuditResult.FAILED if report.status is ReportStatus.FAILED else None
    audit_service.note(http, resource_id=report.id, result=failed, format=request.format, status=report.status.value)
    return _response(report, report.investigation)


@router.get("", response_model=ReportListResponse)
def list_reports(investigation_id: int, user: CurrentUser, db: DbSession) -> ReportListResponse:
    """The investigation's reports, newest first."""
    investigation, reports = report_service.list_reports(db, user, investigation_id)
    return ReportListResponse(items=[_response(r, investigation) for r in reports], total=len(reports))


@router.get("/{report_id}", response_model=ReportResponse)
def get_report(investigation_id: int, report_id: int, user: CurrentUser, db: DbSession) -> ReportResponse:
    investigation, report = report_service.get_report(db, user, investigation_id, report_id)
    return _response(report, investigation)


@router.get("/{report_id}/download", response_class=FileResponse, responses={200: {"content": {"application/octet-stream": {}}}},
            dependencies=[per_user("report-download", "report_downloads_per_minute", 60)])
def download_report(investigation_id: int, report_id: int, user: CurrentUser, db: DbSession, storage: Storage) -> FileResponse:
    """The generated file (owner only; 404 for anything else, including a missing file)."""
    investigation, report, path = report_service.report_file(db, user, investigation_id, report_id, storage)
    return FileResponse(
        path,
        media_type=FORMATS[report.report_type][1],
        filename=download_name(investigation.name, report.report_type),
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(investigation_id: int, report_id: int, user: CurrentUser, db: DbSession, storage: Storage) -> Response:
    """Delete the report and its file. The investigation's data is not affected."""
    report_service.delete_report(db, user, investigation_id, report_id, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
