"""Report lifecycle and security: create, list, get, download, delete; ownership; safe files and names."""

# ruff: noqa: F811  (fixtures are shared by importing them from tests.test_correlations)

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Investigation, InvestigationInput, Report, ReportType
from app.services import report_service
from app.services.report_service import download_name
from tests.conftest import API, AuthHeaders
from tests.test_correlations import add_input, inv, user_a, user_b  # noqa: F401

STORAGE = Path(get_settings().storage_dir).resolve()


def create(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, fmt: str = "json") -> dict:
    response = client.post(f"{inv.url}/reports", json={"format": fmt}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def stored_file(db: Session, report_id: int) -> Path:
    db.expire_all()
    return STORAGE / db.get(Report, report_id).file_path


@pytest.mark.parametrize(("fmt", "mime", "suffix"), [
    ("pdf", "application/pdf", ".pdf"), ("json", "application/json", ".json"),
    ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"), ("csv", "application/zip", "_CSV.zip"),
])  # fmt: skip
def test_lifecycle(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, fmt: str, mime: str, suffix: str) -> None:
    add_input(db, inv.id, "alice")
    report = create(client, inv, user_a, fmt)
    assert (report["format"], report["status"], report["mime_type"], report["error"]) == (fmt, "COMPLETED", mime, None)
    assert report["filename"] == f"ReconVision_Investigation_Correlations{suffix}" and len(report["sha256"]) == 64
    assert "file_path" not in report and "storage" not in str(report)

    assert client.get(f"{inv.url}/reports/{report['id']}", headers=user_a).json() == report
    listed = client.get(f"{inv.url}/reports", headers=user_a).json()
    assert (listed["total"], listed["items"][0]["id"]) == (1, report["id"])

    download = client.get(f"{inv.url}/reports/{report['id']}/download", headers=user_a)
    assert download.status_code == 200 and download.headers["content-type"].startswith(mime)
    assert download.headers["content-disposition"] == f'attachment; filename="{report["filename"]}"'
    assert download.headers["cache-control"] == "no-store"
    assert len(download.content) == report["file_size"]

    path = stored_file(db, report["id"])
    assert path.is_file() and path.is_relative_to(STORAGE / "reports" / f"inv-{inv.id}")
    assert client.delete(f"{inv.url}/reports/{report['id']}", headers=user_a).status_code == 204
    assert not path.exists()
    assert client.get(f"{inv.url}/reports", headers=user_a).json()["total"] == 0
    assert client.get(f"{inv.url}/reports/{report['id']}/download", headers=user_a).status_code == 404
    assert db.scalar(select(func.count()).select_from(InvestigationInput)) == 1  # deleting a report never deletes data


def test_reports_are_newest_first(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    ids = [create(client, inv, user_a, fmt)["id"] for fmt in ("json", "csv", "pdf")]
    assert [r["id"] for r in client.get(f"{inv.url}/reports", headers=user_a).json()["items"]] == ids[::-1]


def test_ownership_and_isolation(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    report = create(client, inv, user_a)
    base = f"{inv.url}/reports"
    for method, path in [("post", ""), ("get", ""), ("get", f"/{report['id']}"), ("get", f"/{report['id']}/download"), ("delete", f"/{report['id']}")]:
        response = client.request(method, f"{base}{path}", json={"format": "pdf"}, headers=user_b)
        assert response.status_code == 404, (method, path)
        assert client.request(method, f"{base}{path}", json={"format": "pdf"}).status_code == 401, (method, path)
    assert client.get(f"{API}/investigations/999999/reports", headers=user_a).status_code == 404

    other = client.post(f"{API}/investigations", json={"name": "Other"}, headers=user_a).json()["id"]
    cross = f"{API}/investigations/{other}/reports/{report['id']}"
    assert client.get(cross, headers=user_a).status_code == 404
    assert client.get(f"{cross}/download", headers=user_a).status_code == 404
    assert client.delete(cross, headers=user_a).status_code == 404
    assert client.get(f"{base}/999999/download", headers=user_a).status_code == 404
    assert client.get(f"{base}/not-a-number", headers=user_a).status_code == 422
    assert stored_file(db, report["id"]).is_file()  # nothing above removed it


@pytest.mark.parametrize("body", [{"format": "docx"}, {"format": "PDF"}, {}, {"format": "pdf", "file_path": "../x"}])
def test_invalid_requests(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, body: dict) -> None:
    assert client.post(f"{inv.url}/reports", json=body, headers=user_a).status_code == 422


def test_tampered_path_cannot_escape_storage(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    report = create(client, inv, user_a)
    row = db.get(Report, report["id"])
    row.file_path = "../../../../Windows/win.ini"
    db.commit()
    assert client.get(f"{inv.url}/reports/{report['id']}/download", headers=user_a).status_code == 404


@pytest.mark.parametrize("name", ["../../etc/passwd", 'a\r\nContent-Type: text/html"; x', "C:\\evil:*?<>|.exe", "  ", "Ünïcödé 名前"])
def test_download_names_are_safe(name: str) -> None:
    filename = download_name(name, ReportType.PDF)
    assert filename.startswith("ReconVision_Investigation_") and filename.endswith(".pdf")
    middle = filename.removeprefix("ReconVision_Investigation_").removesuffix(".pdf")
    assert middle and all(c.isascii() and (c.isalnum() or c in "_-") for c in middle)


def test_closed_investigations_can_still_export(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    for status in ("COMPLETED", "ARCHIVED"):
        client.patch(inv.url, json={"status": status}, headers=user_a)
        assert create(client, inv, user_a, "pdf")["status"] == "COMPLETED"
    assert client.get(inv.url, headers=user_a).json()["status"] == "ARCHIVED"  # the export did not change the investigation


def test_generation_failure_is_recorded_safely(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_snapshot):  # noqa: ANN001, ANN202
        raise RuntimeError("secret internal detail /srv/path")

    monkeypatch.setattr(report_service, "render_json", boom)
    files = lambda: set((STORAGE / "reports").glob("*/*"))  # noqa: E731 - the test storage dir is shared per session
    before = files()
    report = client.post(f"{inv.url}/reports", json={"format": "json"}, headers=user_a).json()
    assert report["status"] == "FAILED" and report["error"] == report_service.FAILED_MESSAGE
    assert "secret" not in str(report) and report["file_size"] is None
    assert client.get(f"{inv.url}/reports/{report['id']}/download", headers=user_a).status_code == 404
    assert files() == before  # no partial file left behind


def test_deleting_the_investigation_removes_report_files(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    path = stored_file(db, create(client, inv, user_a, "pdf")["id"])
    assert path.is_file()
    assert client.delete(inv.url, headers=user_a).status_code == 204
    assert not path.exists()
    assert db.scalar(select(func.count()).select_from(Investigation)) == 0
