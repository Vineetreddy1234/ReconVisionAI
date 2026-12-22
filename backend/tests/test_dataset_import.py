from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cv.dataset_import import import_dataset
from app.cv.storage import ImageStorage
from app.models import Face, Image, ImageSourceType, ImageStatus
from app.services.image_service import ImagePipeline, get_image_pipeline
from tests.image_fixtures import SVG, blank_image, face_jpeg


@pytest.fixture
def pipeline(tmp_path: Path) -> ImagePipeline:
    default = get_image_pipeline()
    return ImagePipeline(ImageStorage(tmp_path / "storage"), default.detector, default.limits)


def make_dataset(root: Path, with_source: bool = True) -> Path:
    folder = root / "consented-set"
    (folder / "nested").mkdir(parents=True)
    if with_source:
        (folder / "SOURCE.md").write_text("Synthetic images generated for tests; no real people.")
    (folder / "one_face.jpg").write_bytes(face_jpeg(1))
    (folder / "nested" / "two_faces.jpg").write_bytes(face_jpeg(2))
    (folder / "copy_of_one_face.jpg").write_bytes(face_jpeg(1))  # same bytes -> duplicate
    (folder / "blank.png").write_bytes(blank_image("PNG"))
    (folder / "fake.jpg").write_bytes(SVG)
    (folder / "notes.txt").write_text("ignored: not an image suffix")
    return folder


def test_dataset_requires_source_record(db: Session, tmp_path: Path, pipeline: ImagePipeline) -> None:
    with pytest.raises(ValueError, match="SOURCE.md"):
        import_dataset(db, make_dataset(tmp_path, with_source=False), pipeline)
    assert db.scalars(select(Image)).all() == []


def test_dataset_import_validates_dedupes_and_detects(db: Session, tmp_path: Path, pipeline: ImagePipeline) -> None:
    summary = import_dataset(db, make_dataset(tmp_path), pipeline)
    assert (summary.imported, summary.duplicates) == (3, 1)
    assert summary.rejected == [("fake.jpg", "The file is not a valid JPEG, PNG or WebP image")]
    images = db.scalars(select(Image).order_by(Image.file_name)).all()
    assert {(i.file_name, i.investigation_id, i.source_type, i.status) for i in images} == {
        ("blank.png", None, ImageSourceType.AUTHORIZED_DATASET, ImageStatus.READY),
        # Imported in sorted path order, so the identical one_face.jpg is the skipped duplicate.
        ("copy_of_one_face.jpg", None, ImageSourceType.AUTHORIZED_DATASET, ImageStatus.READY),
        ("two_faces.jpg", None, ImageSourceType.AUTHORIZED_DATASET, ImageStatus.READY),
    }
    assert all(i.file_path.startswith("images/datasets/") for i in images)
    assert len(db.scalars(select(Face)).all()) == 3

    again = import_dataset(db, make_dataset(tmp_path / "again"), pipeline)  # re-import is idempotent
    assert (again.imported, again.duplicates) == (0, 4)


def test_dataset_images_are_not_exposed_through_the_api(client: TestClient, db: Session, tmp_path: Path, pipeline: ImagePipeline, user_a) -> None:
    import_dataset(db, make_dataset(tmp_path), pipeline)
    investigation_id = client.post("/api/v1/investigations", json={"name": "x"}, headers=user_a).json()["id"]
    assert client.get(f"/api/v1/investigations/{investigation_id}/images", headers=user_a).json()["total"] == 0
    dataset_image = db.scalars(select(Image)).first()
    assert client.get(f"/api/v1/investigations/{investigation_id}/images/{dataset_image.id}", headers=user_a).status_code == 404
