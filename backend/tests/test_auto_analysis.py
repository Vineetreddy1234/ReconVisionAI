"""Analysis that runs by itself after uploads and discovery, so the investigator needn't press extra buttons."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.embedding_service import EmbeddingPipeline, get_embedding_pipeline
from tests.conftest import API, AuthHeaders
from tests.image_fixtures import blank_image, face_jpeg
from tests.test_embedding import requires_sface


def new_investigation(client: TestClient, headers: AuthHeaders) -> str:
    return f"{API}/investigations/{client.post(f'{API}/investigations', json={'name': 'Auto'}, headers=headers).json()['id']}"


def upload(client: TestClient, url: str, headers: AuthHeaders, data: bytes, name: str = "a.jpg"):
    return client.post(f"{url}/images", files={"file": (name, data, "image/jpeg")}, headers=headers)


@requires_sface
def test_upload_embeds_faces_and_builds_evidence(client: TestClient, user_a: AuthHeaders) -> None:
    url = new_investigation(client, user_a)
    assert upload(client, url, user_a, face_jpeg(2)).status_code == 201

    status = client.get(f"{url}/embeddings/status", headers=user_a).json()
    assert (status["total_faces"], status["ready"], status["pending"]) == (2, 2, 0)  # no "Generate Embeddings" press
    kinds = {item["evidence_type"] for item in client.get(f"{url}/evidence", headers=user_a).json()["items"]}
    assert {"IMAGE", "FACE"} <= kinds  # no "Process Evidence & Correlations" press


def test_upload_without_faces_skips_embedding(client: TestClient, user_a: AuthHeaders) -> None:
    url = new_investigation(client, user_a)
    assert upload(client, url, user_a, blank_image("JPEG"), "empty.jpg").status_code == 201
    assert client.get(f"{url}/embeddings/status", headers=user_a).json()["total_faces"] == 0


def test_upload_still_succeeds_when_the_embedding_model_is_missing(client: TestClient, user_a: AuthHeaders) -> None:
    from app.services.embedding_service import get_embedding_pipeline as real

    base = real()
    app.dependency_overrides[get_embedding_pipeline] = lambda: EmbeddingPipeline(base.storage, base.detector, None)
    try:
        url = new_investigation(client, user_a)
        response = upload(client, url, user_a, face_jpeg(1))
        assert response.status_code == 201 and response.json()["face_count"] == 1
        assert client.get(f"{url}/embeddings/status", headers=user_a).json()["ready"] == 0
    finally:
        app.dependency_overrides.pop(get_embedding_pipeline, None)
