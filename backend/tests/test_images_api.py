"""Image upload, processing, reads and deletion through the real API (real YuNet detector)."""

import hashlib
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.cv.detection import DetectorUnavailable, RawDetection, YuNetFaceDetector
from app.cv.storage import get_image_storage
from app.cv.validation import ImageLimits
from app.main import app
from app.models import Face, Image, ImageStatus
from app.services.image_service import ImagePipeline, get_image_pipeline
from tests.conftest import API, AuthHeaders
from tests.image_fixtures import SVG, blank_image, face_jpeg


@pytest.fixture
def investigation_url(client: TestClient, user_a: AuthHeaders) -> str:
    investigation_id = client.post(f"{API}/investigations", json={"name": "Images"}, headers=user_a).json()["id"]
    return f"{API}/investigations/{investigation_id}"


def upload(client: TestClient, url: str, headers: AuthHeaders, data: bytes, name: str = "photo.jpg", content_type: str = "image/jpeg"):
    return client.post(f"{url}/images", files={"file": (name, data, content_type)}, headers=headers)


def uploaded(client: TestClient, url: str, headers: AuthHeaders, data: bytes, **kwargs) -> dict:
    response = upload(client, url, headers, data, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def use_detector() -> Iterator:
    """Swap the detector for one test (real storage and limits)."""

    def install(detector) -> None:
        app.dependency_overrides[get_image_pipeline] = lambda: ImagePipeline(get_image_storage(), detector, ImageLimits.from_settings())

    yield install
    app.dependency_overrides.pop(get_image_pipeline, None)


# --- Upload -----------------------------------------------------------------------------------------


def test_upload_processes_and_returns_metadata(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    data = face_jpeg(2)
    body = uploaded(client, investigation_url, user_a, data)
    assert body["status"] == "READY"
    assert body["face_count"] == 2
    assert (body["mime_type"], body["width"], body["height"], body["file_size"]) == ("image/jpeg", 640, 480, len(data))
    assert body["sha256"] == hashlib.sha256(data).hexdigest()
    assert body["source_type"] == "UPLOADED" and body["processing_error"] is None and body["processed_at"]
    assert "file_path" not in body and "path" not in str(body).lower()


@pytest.mark.parametrize("image_format", ["PNG", "WEBP"])
def test_png_and_webp_accepted(client: TestClient, investigation_url: str, user_a: AuthHeaders, image_format: str) -> None:
    body = uploaded(client, investigation_url, user_a, blank_image(image_format), name=f"x.{image_format.lower()}")
    assert body["mime_type"] == f"image/{image_format.lower()}"


def test_no_face_is_ready_with_zero_faces(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    body = uploaded(client, investigation_url, user_a, blank_image("JPEG", 320, 240))
    assert (body["status"], body["face_count"]) == ("READY", 0)


@pytest.mark.parametrize(("data", "name", "content_type"), [(SVG, "x.svg", "image/svg+xml"), (b"%PDF-1.4", "x.jpg", "image/jpeg"), (b"<html>", "x.png", "image/png")])
def test_invalid_files_rejected_regardless_of_name_and_type(
    client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, data: bytes, name: str, content_type: str
) -> None:
    response = upload(client, investigation_url, user_a, data, name=name, content_type=content_type)
    assert (response.status_code, response.json()) == (422, {"detail": "The file is not a valid JPEG, PNG or WebP image"})
    assert db.scalars(select(Image)).all() == []


def test_oversized_upload_rejected(client: TestClient, investigation_url: str, user_a: AuthHeaders, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_image_size_mb", 1)
    response = upload(client, investigation_url, user_a, b"\xff\xd8" + b"\x00" * (2 * 1024 * 1024))
    assert (response.status_code, response.json()) == (413, {"detail": "Images must be at most 1 MB"})


def test_oversized_dimensions_rejected(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    response = upload(client, investigation_url, user_a, blank_image("PNG", 9000, 8), name="wide.png")
    assert response.status_code == 422 and "dimensions" in response.json()["detail"]


def test_missing_file_field_rejected(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    assert client.post(f"{investigation_url}/images", data={"other": "x"}, headers=user_a).status_code == 422


def test_duplicate_upload_conflicts_without_new_record_or_file(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    data = face_jpeg(1)
    uploaded(client, investigation_url, user_a, data)
    files_before = sorted(get_image_storage().root.rglob("*.jpg"))
    response = upload(client, investigation_url, user_a, data, name="renamed.jpg")
    assert (response.status_code, response.json()) == (409, {"detail": "This image has already been uploaded to this investigation"})
    assert len(db.scalars(select(Image)).all()) == 1
    assert sorted(get_image_storage().root.rglob("*.jpg")) == files_before


def test_same_image_allowed_in_another_investigation(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    data = face_jpeg(1)
    uploaded(client, investigation_url, user_a, data)
    other = client.post(f"{API}/investigations", json={"name": "Other"}, headers=user_a).json()["id"]
    uploaded(client, f"{API}/investigations/{other}", user_a, data)


@pytest.mark.parametrize("status", ["COMPLETED", "ARCHIVED"])
def test_closed_investigation_rejects_uploads(client: TestClient, investigation_url: str, user_a: AuthHeaders, status: str) -> None:
    client.patch(investigation_url, json={"status": status}, headers=user_a)
    assert upload(client, investigation_url, user_a, face_jpeg(1)).status_code == 409


def test_client_filename_never_becomes_a_path(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    body = uploaded(client, investigation_url, user_a, face_jpeg(1), name="../../../../outside.jpg")
    assert body["file_name"] == "outside.jpg"
    image = db.get(Image, body["id"])
    investigation_id = investigation_url.rsplit("/", 1)[1]
    assert image.file_path.startswith(f"images/inv-{investigation_id}/") and "outside" not in image.file_path
    stored = get_image_storage().path(image.file_path)
    assert stored.is_file() and stored.is_relative_to(get_image_storage().root)
    assert hashlib.sha256(stored.read_bytes()).hexdigest() == body["sha256"]  # stored unmodified


# --- Processing states --------------------------------------------------------------------------------


def test_processing_goes_through_processing_state(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, use_detector) -> None:
    seen: list[str] = []

    class Spy:
        real = YuNetFaceDetector()

        def detect(self, image_bgr: np.ndarray) -> list[RawDetection]:
            db.expire_all()
            seen.append(db.scalars(select(Image)).one().status.value)
            return self.real.detect(image_bgr)

    use_detector(Spy())
    body = uploaded(client, investigation_url, user_a, face_jpeg(1))
    assert seen == ["PROCESSING"]
    assert body["status"] == "READY"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (DetectorUnavailable("model missing"), "Face detection is unavailable on this server"),
        (RuntimeError("opencv exploded at C:\\secret\\path"), "The image could not be analysed"),
        (MemoryError(), "The image could not be analysed with the available resources"),
    ],
)
def test_processing_failure_is_recorded_safely(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, use_detector, error: Exception, message: str) -> None:
    class Failing:
        def detect(self, image_bgr):
            raise error

    use_detector(Failing())
    body = uploaded(client, investigation_url, user_a, face_jpeg(1))
    assert (body["status"], body["processing_error"], body["face_count"]) == ("FAILED", message, 0)
    assert "secret" not in str(body) and "Traceback" not in str(body)
    assert db.get(Image, body["id"]).status is ImageStatus.FAILED


def test_bad_detector_output_never_reaches_database(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, use_detector) -> None:
    class Wild:
        def detect(self, image_bgr):
            return [RawDetection(-50, -50, 120, 120, 0.9), RawDetection(5000, 5000, 10, 10, 0.9), RawDetection(600, 400, 400, 400, 1.7)]

    use_detector(Wild())
    body = uploaded(client, investigation_url, user_a, face_jpeg(1))
    faces = client.get(f"{investigation_url}/images/{body['id']}/faces", headers=user_a).json()
    assert [(f["x"], f["y"], f["width"], f["height"]) for f in faces] == [(0, 0, 70, 70), (600, 400, 40, 80)]
    assert all(0 <= f["quality_score"] <= 1 for f in faces)


# --- Reads ------------------------------------------------------------------------------------------


def test_faces_endpoint(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    body = uploaded(client, investigation_url, user_a, face_jpeg(3, width=900))
    faces = client.get(f"{investigation_url}/images/{body['id']}/faces", headers=user_a).json()
    assert [f["face_index"] for f in faces] == [0, 1, 2]
    assert set(faces[0]) == {"id", "face_index", "x", "y", "width", "height", "quality_score"}
    for face in faces:
        assert face["x"] + face["width"] <= 900 and face["y"] + face["height"] <= 480


def test_list_and_detail(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    first = uploaded(client, investigation_url, user_a, face_jpeg(1))
    second = uploaded(client, investigation_url, user_a, blank_image("PNG"), name="blank.png")
    page = client.get(f"{investigation_url}/images", headers=user_a).json()
    assert (page["total"], [i["id"] for i in page["items"]]) == (2, [second["id"], first["id"]])
    assert [i["face_count"] for i in page["items"]] == [0, 1]
    assert client.get(f"{investigation_url}/images", params={"limit": 1, "offset": 1}, headers=user_a).json()["items"][0]["id"] == first["id"]
    assert client.get(f"{investigation_url}/images/{first['id']}", headers=user_a).json() == first


def test_file_endpoint_serves_stored_bytes_safely(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    data = face_jpeg(1)
    body = uploaded(client, investigation_url, user_a, data, name='evil"\r\nX-Injected: 1.jpg')
    response = client.get(f"{investigation_url}/images/{body['id']}/file", headers=user_a)
    assert response.status_code == 200 and response.content == data
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["content-disposition"] == f'inline; filename="image-{body["id"]}.jpg"'
    assert "x-injected" not in response.headers


def test_storage_is_not_publicly_served(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    body = uploaded(client, investigation_url, user_a, face_jpeg(1))
    relative = db.get(Image, body["id"]).file_path
    for url in (f"/storage/{relative}", f"/{relative}", f"/static/{relative}"):
        assert client.get(url, headers=user_a).status_code == 404


def test_missing_image_404(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    for path in ("/images/999", "/images/999/faces", "/images/999/file"):
        assert client.get(f"{investigation_url}{path}", headers=user_a).json() == {"detail": "Image not found"}


# --- Deletion ---------------------------------------------------------------------------------------


def test_delete_image_removes_faces_and_file(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    body = uploaded(client, investigation_url, user_a, face_jpeg(2))
    stored = get_image_storage().path(db.get(Image, body["id"]).file_path)
    assert stored.is_file() and len(db.scalars(select(Face)).all()) == 2
    assert client.delete(f"{investigation_url}/images/{body['id']}", headers=user_a).status_code == 204
    db.expire_all()
    assert db.scalars(select(Face)).all() == [] and db.scalars(select(Image)).all() == []
    assert not stored.exists()
    assert client.get(f"{investigation_url}/images/{body['id']}", headers=user_a).status_code == 404


def test_deleting_investigation_removes_image_files(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    body = uploaded(client, investigation_url, user_a, face_jpeg(1))
    stored: Path = get_image_storage().path(db.get(Image, body["id"]).file_path)
    assert client.delete(investigation_url, headers=user_a).status_code == 204
    assert not stored.exists()
    db.expire_all()
    assert db.scalars(select(Face)).all() == []


# --- Security ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path"), [("post", "/images"), ("get", "/images"), ("get", "/images/1"), ("get", "/images/1/faces"), ("get", "/images/1/file"), ("delete", "/images/1")])
def test_image_routes_require_auth(client: TestClient, investigation_url: str, method: str, path: str) -> None:
    assert client.request(method, f"{investigation_url}{path}").status_code == 401


def test_other_user_cannot_reach_images(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    image_id = uploaded(client, investigation_url, user_a, face_jpeg(1))["id"]
    not_found = {"detail": "Investigation not found"}
    for method, path in [("get", "/images"), ("get", f"/images/{image_id}"), ("get", f"/images/{image_id}/file"), ("get", f"/images/{image_id}/faces"), ("delete", f"/images/{image_id}")]:
        response = client.request(method, f"{investigation_url}{path}", headers=user_b)
        assert (response.status_code, response.json()) == (404, not_found), path
    response = upload(client, investigation_url, user_b, face_jpeg(2))
    assert (response.status_code, response.json()) == (404, not_found)

    # B's own investigation id does not unlock A's image id.
    own = client.post(f"{API}/investigations", json={"name": "B"}, headers=user_b).json()["id"]
    for path in (f"/images/{image_id}", f"/images/{image_id}/file", f"/images/{image_id}/faces"):
        assert client.get(f"{API}/investigations/{own}{path}", headers=user_b).json() == {"detail": "Image not found"}
    assert client.delete(f"{API}/investigations/{own}/images/{image_id}", headers=user_b).status_code == 404
    db.expire_all()
    assert db.get(Image, image_id) is not None and len(db.scalars(select(Face)).all()) == 1


def test_content_length_guard_rejects_before_parsing(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    limit = get_settings().max_image_size_mb * 1024 * 1024
    response = client.post(
        f"{investigation_url}/images",
        content=b"x" * 10,
        headers={**user_a, "content-type": "multipart/form-data; boundary=x", "content-length": str(limit + 200_000)},
    )
    assert (response.status_code, response.json()) == (413, {"detail": f"Images must be at most {get_settings().max_image_size_mb} MB"})
