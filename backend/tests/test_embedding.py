"""The local SFace embedding model, vector handling and storage rules."""

import struct
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cv import fetch_models
from app.cv.detection import YuNetFaceDetector, detection_view
from app.cv.embedding import (
    SFACE_INFO,
    FaceNotAligned,
    SFaceEmbedder,
    from_bytes,
    iou,
    landmarks_for,
    normalize,
    to_bytes,
)
from app.models import Embedding, EmbeddingStatus, Face, Image, ImageSourceType
from tests.image_fixtures import canvas, draw_cartoon_face, faces_canvas

requires_sface = pytest.mark.skipif(
    not fetch_models.is_installed(fetch_models.SFACE),
    reason="SFace weights not installed: run `python -m app.cv.fetch_models`",
)

VARIANT = {"skin": (90, 130, 200), "eye_spacing": 0.2, "brow_tilt": 0.04}


@pytest.fixture(scope="module")
def models() -> tuple[YuNetFaceDetector, SFaceEmbedder]:
    return YuNetFaceDetector(), SFaceEmbedder()


def embed_all(models, image: np.ndarray) -> list[np.ndarray]:
    detector, embedder = models
    view, _ = detection_view(image)
    return [embedder.embed(view, raw.row) for raw in detector.detect(view)]


# --- Model --------------------------------------------------------------------------------------------


@requires_sface
def test_model_info_and_vector_properties(models) -> None:
    assert (SFACE_INFO.name, SFACE_INFO.version, SFACE_INFO.dimension, SFACE_INFO.key) == ("sface", "2021dec", 128, "sface_2021dec")
    [vector] = embed_all(models, faces_canvas(1))
    assert vector.shape == (128,) and vector.dtype == np.dtype("<f4")
    assert np.all(np.isfinite(vector))
    assert abs(float(np.linalg.norm(vector)) - 1.0) < 1e-5


@requires_sface
def test_embeddings_are_deterministic(models) -> None:
    assert np.array_equal(embed_all(models, faces_canvas(2))[0], embed_all(models, faces_canvas(2))[0])


@requires_sface
def test_same_drawing_is_more_similar_than_a_different_drawing(models) -> None:
    """Checks ranking behaviour of the real model on synthetic faces; says nothing about identity."""
    base = embed_all(models, faces_canvas(1))[0]
    moved = canvas()
    draw_cartoon_face(moved, 250, 260, 170)
    variant = canvas()
    draw_cartoon_face(variant, 320, 240, 190, **VARIANT)
    same_score = float(base @ embed_all(models, moved)[0])
    variant_score = float(base @ embed_all(models, variant)[0])
    assert same_score > variant_score


def test_missing_model_file_is_reported(tmp_path: Path) -> None:
    from app.cv.embedding import EmbeddingModelUnavailable

    with pytest.raises(EmbeddingModelUnavailable):
        SFaceEmbedder(tmp_path / "missing.onnx")


def test_fetch_models_verifies_checksums(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch_models, "MODELS_DIR", tmp_path)
    model = fetch_models.ModelFile(name="m.onnx", url="https://example.invalid/m.onnx", sha256="0" * 64, license="test")
    assert not fetch_models.is_installed(model)
    (tmp_path / "m.onnx").write_bytes(b"tampered")
    assert not fetch_models.is_installed(model)  # present but wrong hash


# --- Vector handling ----------------------------------------------------------------------------------


def test_normalize_produces_unit_float32() -> None:
    vector = normalize(np.array([3.0, 4.0]))
    assert vector.dtype == np.dtype("<f4") and np.allclose(vector, [0.6, 0.8])


@pytest.mark.parametrize("bad", [np.zeros(4), np.array([1.0, np.nan]), np.array([np.inf, 1.0])])
def test_normalize_rejects_degenerate_vectors(bad: np.ndarray) -> None:
    with pytest.raises(ValueError):
        normalize(bad)


def test_vector_serialization_round_trips_as_little_endian_float32() -> None:
    vector = normalize(np.arange(1, 129, dtype=np.float64))
    data = to_bytes(vector)
    assert len(data) == 128 * 4
    assert np.array_equal(from_bytes(data), vector)
    assert data[:4] == struct.pack("<f", float(vector[0]))  # explicitly little-endian float32


def test_iou_and_landmark_matching() -> None:
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 5, 5)) == 0.0
    rows = [(100.0, 100.0, 50.0, 60.0, *([0.0] * 11)), (300.0, 100.0, 50.0, 60.0, *([1.0] * 11))]
    assert landmarks_for((600, 200, 100, 120), 0.5, rows) is rows[1]  # stored box is in original pixels
    with pytest.raises(FaceNotAligned):
        landmarks_for((10, 10, 20, 20), 1.0, rows)
    with pytest.raises(FaceNotAligned):
        landmarks_for((10, 10, 20, 20), 1.0, [])


# --- Storage rules ------------------------------------------------------------------------------------


@pytest.fixture
def face(db: Session, investigation) -> Face:
    image = Image(
        investigation=investigation, file_name="a.jpg", file_path="images/inv-1/a.jpg", mime_type="image/jpeg",
        sha256="a" * 64, width=10, height=10, file_size=1, source_type=ImageSourceType.UPLOADED,
    )  # fmt: skip
    face = Face(image=image, face_index=0, x=0, y=0, width=5, height=5)
    db.add(face)
    db.commit()
    return face


def embedding(face: Face, version: str = "2021dec", **fields) -> Embedding:
    defaults = {"status": EmbeddingStatus.READY, "vector": to_bytes(normalize(np.ones(128))), "dimension": 128}
    return Embedding(face_id=face.id, model_name="sface", model_version=version, **(defaults | fields))


def test_one_embedding_per_face_and_model_version(db: Session, face: Face) -> None:
    db.add(embedding(face))
    db.commit()
    db.add(embedding(face))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_different_model_versions_coexist(db: Session, face: Face) -> None:
    db.add_all([embedding(face, "2021dec"), embedding(face, "2099test")])
    db.commit()


@pytest.mark.parametrize(
    "fields",
    [{"vector": None}, {"vector": b"\x00" * 16}, {"status": "SOMETHING"}],
    ids=["ready-without-vector", "wrong-length", "bad-status"],
)
def test_database_rejects_inconsistent_embeddings(db: Session, face: Face, fields: dict) -> None:
    db.add(embedding(face, **fields))
    with pytest.raises((IntegrityError, LookupError)):
        db.commit()
    db.rollback()


def test_failed_embedding_has_no_vector(db: Session, face: Face) -> None:
    db.add(embedding(face, status=EmbeddingStatus.FAILED, vector=None, processing_error="The face could not be aligned for embedding"))
    db.commit()
