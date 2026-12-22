"""Embedding generation and similarity search through the real API, with the real local models."""

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cv.detection import RawDetection
from app.cv.embedding import normalize, to_bytes
from app.cv.storage import get_image_storage
from app.main import app
from app.models import Embedding, EmbeddingStatus, Image, SimilarityResult
from app.services.embedding_service import EmbeddingPipeline, get_embedding_pipeline
from tests.conftest import API, AuthHeaders
from tests.image_fixtures import canvas, draw_cartoon_face, encode, face_jpeg
from tests.test_embedding import VARIANT, requires_sface

pytestmark = requires_sface


@pytest.fixture(autouse=True)
def manual_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests drive the embedding engine through its manual endpoint, so the automatic follow-up after
    uploads is switched off here; tests/test_auto_analysis.py covers the automatic path."""
    from app.services import auto_analysis

    monkeypatch.setattr(auto_analysis, "refresh", lambda *args, **kwargs: None)


@pytest.fixture
def investigation_url(client: TestClient, user_a: AuthHeaders) -> str:
    investigation_id = client.post(f"{API}/investigations", json={"name": "Similarity"}, headers=user_a).json()["id"]
    return f"{API}/investigations/{investigation_id}"


def upload(client: TestClient, url: str, headers: AuthHeaders, data: bytes, name: str) -> dict:
    response = client.post(f"{url}/images", files={"file": (name, data, "image/jpeg")}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def variant_jpeg() -> bytes:
    image = canvas()
    draw_cartoon_face(image, 320, 240, 190, **VARIANT)
    return encode(image)


@pytest.fixture
def faces(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> dict[str, int]:
    """two.jpg: two identical drawings; variant.jpg: a visibly different drawing. Embeddings generated."""
    upload(client, investigation_url, user_a, face_jpeg(2), "two.jpg")
    upload(client, investigation_url, user_a, variant_jpeg(), "variant.jpg")
    assert client.post(f"{investigation_url}/embeddings/process", headers=user_a).status_code == 200
    listed = client.get(f"{investigation_url}/faces", headers=user_a).json()
    by_name = {(f["image_file_name"], f["face_index"]): f["id"] for f in listed}
    return {"left": by_name[("two.jpg", 0)], "right": by_name[("two.jpg", 1)], "variant": by_name[("variant.jpg", 0)]}


def search(client: TestClient, url: str, headers: AuthHeaders, face_id: int, **body):
    return client.post(f"{url}/faces/{face_id}/similarity", json=body, headers=headers)


@pytest.fixture
def override_pipeline():
    def install(**changes) -> None:
        from app.services.embedding_service import get_embedding_pipeline as real

        base = real()
        app.dependency_overrides[get_embedding_pipeline] = lambda: EmbeddingPipeline(
            changes.get("storage", base.storage), changes.get("detector", base.detector), changes.get("embedder", base.embedder)
        )

    yield install
    app.dependency_overrides.pop(get_embedding_pipeline, None)


# --- Embedding generation -----------------------------------------------------------------------------


def test_status_and_generation(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    upload(client, investigation_url, user_a, face_jpeg(2), "two.jpg")
    upload(client, investigation_url, user_a, face_jpeg(0), "empty.jpg")
    status = client.get(f"{investigation_url}/embeddings/status", headers=user_a).json()
    assert status["model"] == {"name": "sface", "version": "2021dec", "dimension": 128, "key": "sface_2021dec"}
    assert (status["model_available"], status["total_faces"], status["ready"], status["failed"], status["pending"]) == (True, 2, 0, 0, 2)

    run = client.post(f"{investigation_url}/embeddings/process", headers=user_a).json()
    assert (run["faces_processed"], run["embeddings_created"], run["failed"], run["already_processed"]) == (2, 2, 0, 0)
    stored = db.scalars(select(Embedding)).all()
    assert len(stored) == 2 and {e.status for e in stored} == {EmbeddingStatus.READY}
    assert all(len(e.vector) == 128 * 4 and e.model_version == "2021dec" for e in stored)

    again = client.post(f"{investigation_url}/embeddings/process", headers=user_a).json()
    assert (again["faces_processed"], again["embeddings_created"], again["already_processed"]) == (0, 0, 2)
    assert db.scalar(select(func.count()).select_from(Embedding)) == 2
    status = client.get(f"{investigation_url}/embeddings/status", headers=user_a).json()
    assert (status["ready"], status["pending"]) == (2, 0)


def test_new_faces_become_pending_and_only_they_are_processed(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    upload(client, investigation_url, user_a, face_jpeg(1), "one.jpg")
    client.post(f"{investigation_url}/embeddings/process", headers=user_a)
    upload(client, investigation_url, user_a, variant_jpeg(), "variant.jpg")
    assert client.get(f"{investigation_url}/embeddings/status", headers=user_a).json()["pending"] == 1
    run = client.post(f"{investigation_url}/embeddings/process", headers=user_a).json()
    assert (run["faces_processed"], run["already_processed"]) == (1, 1)


def test_unalignable_face_fails_without_affecting_image_or_others(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, override_pipeline) -> None:
    upload(client, investigation_url, user_a, face_jpeg(1), "one.jpg")

    class NoLandmarks:
        def detect(self, image):
            return [RawDetection(0, 0, 10, 10, 0.9, None)]

    override_pipeline(detector=NoLandmarks())
    run = client.post(f"{investigation_url}/embeddings/process", headers=user_a).json()
    assert (run["embeddings_created"], run["failed"]) == (0, 1)
    [face] = client.get(f"{investigation_url}/faces", headers=user_a).json()
    assert (face["embedding_status"], face["embedding_error"]) == ("FAILED", "The face could not be aligned for embedding")
    assert db.scalars(select(Image)).one().status.value == "READY"  # the image itself is unaffected

    app.dependency_overrides.pop(get_embedding_pipeline)  # real detector again: the failed face is retried
    retry = client.post(f"{investigation_url}/embeddings/process", headers=user_a).json()
    assert (retry["faces_processed"], retry["embeddings_created"], retry["failed"]) == (1, 1, 0)
    assert db.scalar(select(func.count()).select_from(Embedding)) == 1


def test_unreadable_stored_image_fails_its_faces_safely(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    image = upload(client, investigation_url, user_a, face_jpeg(1), "one.jpg")
    get_image_storage().path(db.get(Image, image["id"]).file_path).write_bytes(b"corrupted after upload")
    run = client.post(f"{investigation_url}/embeddings/process", headers=user_a).json()
    assert run["failed"] == 1
    assert client.get(f"{investigation_url}/faces", headers=user_a).json()[0]["embedding_error"] == "The image could not be read for embedding"


def test_model_not_installed_is_503(client: TestClient, investigation_url: str, user_a: AuthHeaders, override_pipeline) -> None:
    upload(client, investigation_url, user_a, face_jpeg(1), "one.jpg")
    override_pipeline(embedder=None)
    response = client.post(f"{investigation_url}/embeddings/process", headers=user_a)
    assert (response.status_code, response.json()) == (503, {"detail": "The face embedding model is not installed on this server"})
    assert client.get(f"{investigation_url}/embeddings/status", headers=user_a).json()["model_available"] is False


def test_processing_without_faces_conflicts(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    response = client.post(f"{investigation_url}/embeddings/process", headers=user_a)
    assert (response.status_code, response.json()) == (409, {"detail": "No detected faces to process; upload images with faces first"})


@pytest.mark.parametrize("status", ["COMPLETED", "ARCHIVED"])
def test_closed_investigation_blocks_processing_and_search(client: TestClient, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int], status: str) -> None:
    client.patch(investigation_url, json={"status": status}, headers=user_a)
    assert client.post(f"{investigation_url}/embeddings/process", headers=user_a).status_code == 409
    assert search(client, investigation_url, user_a, faces["left"]).status_code == 409
    assert client.get(f"{investigation_url}/faces/{faces['left']}/similarity", headers=user_a).status_code == 200  # reading stays allowed


# --- Similarity search --------------------------------------------------------------------------------


def test_search_ranks_excludes_query_and_flags_same_image(client: TestClient, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    body = search(client, investigation_url, user_a, faces["left"], top_k=10, threshold=0.0).json()
    ids = [r["face_id"] for r in body["results"]]
    assert faces["left"] not in ids
    assert ids == [faces["right"], faces["variant"]]  # identical drawing ranks above the different one
    scores = [r["similarity_score"] for r in body["results"]]
    assert scores == sorted(scores, reverse=True) and all(-1 <= s <= 1 for s in scores)
    assert [r["same_image"] for r in body["results"]] == [True, False]
    assert (body["metric"], body["candidates_considered"], body["top_k"], body["threshold"]) == ("cosine", 2, 10, 0.0)
    assert body["model"]["key"] == "sface_2021dec" and body["search_ms"] >= 0
    first = body["results"][0]
    assert {"image_id", "image_file_name", "image_width", "image_height", "box", "quality_score", "image_source_type"} <= set(first)


def test_search_is_reproducible(client: TestClient, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    first = search(client, investigation_url, user_a, faces["left"]).json()["results"]
    second = search(client, investigation_url, user_a, faces["left"]).json()["results"]
    assert [(r["face_id"], r["similarity_score"]) for r in first] == [(r["face_id"], r["similarity_score"]) for r in second]


def test_top_k_and_threshold(client: TestClient, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    all_results = search(client, investigation_url, user_a, faces["left"]).json()["results"]
    assert len(search(client, investigation_url, user_a, faces["left"], top_k=1).json()["results"]) == 1
    cut = (all_results[0]["similarity_score"] + all_results[1]["similarity_score"]) / 2
    kept = search(client, investigation_url, user_a, faces["left"], threshold=round(cut, 3)).json()["results"]
    assert [r["face_id"] for r in kept] == [faces["right"]]


def test_threshold_can_remove_all_candidates(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    search(client, investigation_url, user_a, faces["left"])
    body = search(client, investigation_url, user_a, faces["left"], threshold=1.0).json()
    assert body["results"] == [] and body["candidates_considered"] == 2
    assert db.scalars(select(SimilarityResult)).all() == []  # stored results reflect the latest search


def test_single_face_has_no_candidates(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    upload(client, investigation_url, user_a, face_jpeg(1), "one.jpg")
    client.post(f"{investigation_url}/embeddings/process", headers=user_a)
    [face] = client.get(f"{investigation_url}/faces", headers=user_a).json()
    body = search(client, investigation_url, user_a, face["id"]).json()
    assert (body["results"], body["candidates_considered"]) == ([], 0)


def test_results_persist_and_repeat_searches_do_not_duplicate(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    returned = search(client, investigation_url, user_a, faces["left"]).json()["results"]
    first_ids = set(db.scalars(select(SimilarityResult.id)))
    search(client, investigation_url, user_a, faces["left"])
    assert db.scalar(select(func.count()).select_from(SimilarityResult)) == 2
    assert set(db.scalars(select(SimilarityResult.id))) == first_ids  # updated in place: evidence references stay valid
    stored = client.get(f"{investigation_url}/faces/{faces['left']}/similarity", headers=user_a).json()["results"]
    assert [(r["face_id"], r["similarity_score"]) for r in stored] == [(r["face_id"], r["similarity_score"]) for r in returned]
    row = db.scalars(select(SimilarityResult).where(SimilarityResult.candidate_face_id == faces["right"])).one()
    assert row.model_name == "sface_2021dec" and row.distance == pytest.approx(1 - row.similarity_score)


def test_search_requires_query_embedding(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    upload(client, investigation_url, user_a, face_jpeg(1), "one.jpg")
    [face] = client.get(f"{investigation_url}/faces", headers=user_a).json()
    response = search(client, investigation_url, user_a, face["id"])
    assert (response.status_code, response.json()) == (409, {"detail": "This face has no embedding yet; generate embeddings first"})


def test_mismatched_dimension_candidates_are_never_compared(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    variant = db.scalars(select(Embedding).where(Embedding.face_id == faces["variant"])).one()
    variant.dimension, variant.vector = 64, to_bytes(normalize(np.ones(64)))
    db.commit()
    body = search(client, investigation_url, user_a, faces["left"]).json()
    assert body["candidates_considered"] == 1 and [r["face_id"] for r in body["results"]] == [faces["right"]]


@pytest.mark.parametrize("body", [{"top_k": 0}, {"top_k": 51}, {"threshold": -0.1}, {"threshold": 1.5}, {"top_k": "all"}, {"model": "other"}])
def test_invalid_search_parameters_rejected(client: TestClient, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int], body: dict) -> None:
    assert search(client, investigation_url, user_a, faces["left"], **body).status_code == 422


def test_unknown_face_404(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    assert search(client, investigation_url, user_a, 999).json() == {"detail": "Face not found"}


def test_raw_vectors_never_leave_the_server(client: TestClient, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    responses = [
        client.get(f"{investigation_url}/faces", headers=user_a),
        client.get(f"{investigation_url}/embeddings/status", headers=user_a),
        search(client, investigation_url, user_a, faces["left"]),
        client.get(f"{investigation_url}/faces/{faces['left']}/similarity", headers=user_a),
        client.get(f"{investigation_url}/images/{1}", headers=user_a),
    ]
    for response in responses:
        assert "vector" not in response.text and "embedding\":" not in response.text


def test_deleting_an_image_removes_its_embeddings_and_results(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, faces: dict[str, int]) -> None:
    search(client, investigation_url, user_a, faces["left"])
    variant_image = client.get(f"{investigation_url}/faces", headers=user_a).json()[-1]["image_id"]
    client.delete(f"{investigation_url}/images/{variant_image}", headers=user_a)
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(Embedding)) == 2
    assert [r.candidate_face_id for r in db.scalars(select(SimilarityResult))] == [faces["right"]]


# --- Ownership ----------------------------------------------------------------------------------------


def test_other_user_cannot_reach_embeddings_or_similarity(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders, user_b: AuthHeaders, faces: dict[str, int]) -> None:
    search(client, investigation_url, user_a, faces["left"])
    not_found = {"detail": "Investigation not found"}
    for method, path, body in [
        ("get", "/embeddings/status", None),
        ("post", "/embeddings/process", None),
        ("get", "/faces", None),
        ("post", f"/faces/{faces['left']}/similarity", {"top_k": 5}),
        ("get", f"/faces/{faces['left']}/similarity", None),
    ]:
        response = client.request(method, f"{investigation_url}{path}", json=body, headers=user_b)
        assert (response.status_code, response.json()) == (404, not_found), path

    # B's own investigation id does not unlock A's face ids, and B's searches never see A's faces.
    own_url = f"{API}/investigations/{client.post(f'{API}/investigations', json={'name': 'B'}, headers=user_b).json()['id']}"
    assert search(client, own_url, user_b, faces["left"]).json() == {"detail": "Face not found"}
    assert client.get(f"{own_url}/faces/{faces['left']}/similarity", headers=user_b).json() == {"detail": "Face not found"}
    upload(client, own_url, user_b, face_jpeg(1), "b.jpg")  # same drawing as A's faces
    client.post(f"{own_url}/embeddings/process", headers=user_b)
    [b_face] = client.get(f"{own_url}/faces", headers=user_b).json()
    body = search(client, own_url, user_b, b_face["id"]).json()
    assert (body["candidates_considered"], body["results"]) == (0, [])  # never A's faces


@pytest.mark.parametrize(("method", "path"), [("get", "/embeddings/status"), ("post", "/embeddings/process"), ("get", "/faces"), ("post", "/faces/1/similarity"), ("get", "/faces/1/similarity")])
def test_similarity_routes_require_auth(client: TestClient, investigation_url: str, method: str, path: str) -> None:
    assert client.request(method, f"{investigation_url}{path}").status_code == 401
