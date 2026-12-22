import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Investigation, Profile
from tests.conftest import API, AuthHeaders


@pytest.fixture
def investigation_url(client: TestClient, user_a: AuthHeaders) -> str:
    investigation_id = client.post(f"{API}/investigations", json={"name": "Case"}, headers=user_a).json()["id"]
    return f"{API}/investigations/{investigation_id}"


def add_username(client: TestClient, url: str, headers: AuthHeaders, value: str) -> dict:
    response = client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": value}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def summary(client: TestClient, url: str, headers: AuthHeaders) -> dict:
    response = client.get(f"{url}/summary", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_process_requires_auth(client: TestClient, investigation_url: str) -> None:
    assert client.post(f"{investigation_url}/process").status_code == 401
    assert client.get(f"{investigation_url}/summary").status_code == 401


def test_processing_with_no_inputs_conflicts(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    response = client.post(f"{investigation_url}/process", headers=user_a)
    assert response.status_code == 409
    assert response.json() == {"detail": "Add at least one username before processing"}
    assert client.get(investigation_url, headers=user_a).json()["status"] == "DRAFT"


def test_process_single_username(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "John_Doe")
    response = client.post(f"{investigation_url}/process", headers=user_a)
    assert response.status_code == 200
    body = response.json()
    assert body["investigation_status"] == "ACTIVE"
    assert body["status"] == "READY"
    assert (body["processed_inputs"], body["total_inputs"], body["ready_inputs"]) == (1, 1, 1)
    assert body["processed_at"] is not None

    [item] = client.get(f"{investigation_url}/inputs", headers=user_a).json()
    assert (item["input_value"], item["status"]) == ("john_doe", "READY")
    assert item["processed_at"] == body["processed_at"]


def test_process_multiple_usernames(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    for name in ("alpha", "bravo", "charlie"):
        add_username(client, investigation_url, user_a, name)
    body = client.post(f"{investigation_url}/process", headers=user_a).json()
    assert (body["processed_inputs"], body["total_inputs"], body["ready_inputs"]) == (3, 3, 3)
    assert {item["status"] for item in client.get(f"{investigation_url}/inputs", headers=user_a).json()} == {"READY"}


def test_processing_is_idempotent_and_only_touches_pending(
    client: TestClient, investigation_url: str, user_a: AuthHeaders
) -> None:
    add_username(client, investigation_url, user_a, "alpha")
    first = client.post(f"{investigation_url}/process", headers=user_a).json()

    repeat = client.post(f"{investigation_url}/process", headers=user_a).json()
    assert (repeat["processed_inputs"], repeat["ready_inputs"], repeat["processed_at"]) == (0, 1, None)

    add_username(client, investigation_url, user_a, "bravo")
    assert summary(client, investigation_url, user_a)["processing_status"] == "PENDING"
    second = client.post(f"{investigation_url}/process", headers=user_a).json()
    assert (second["processed_inputs"], second["total_inputs"], second["ready_inputs"]) == (1, 2, 2)

    alpha = next(i for i in client.get(f"{investigation_url}/inputs", headers=user_a).json() if i["input_value"] == "alpha")
    assert alpha["processed_at"] == first["processed_at"]  # already-READY input untouched


def test_processing_does_not_complete_or_fabricate_results(
    client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders
) -> None:
    add_username(client, investigation_url, user_a, "alpha")
    client.post(f"{investigation_url}/process", headers=user_a)
    assert client.get(investigation_url, headers=user_a).json()["status"] == "ACTIVE"
    assert db.scalars(select(Profile)).all() == []  # no OSINT discovery happens in Phase 4


@pytest.mark.parametrize("status", ["COMPLETED", "ARCHIVED"])
def test_closed_investigations_cannot_be_processed(
    client: TestClient, investigation_url: str, user_a: AuthHeaders, status: str
) -> None:
    add_username(client, investigation_url, user_a, "alpha")
    client.patch(investigation_url, json={"status": status}, headers=user_a)
    response = client.post(f"{investigation_url}/process", headers=user_a)
    assert response.status_code == 409
    assert summary(client, investigation_url, user_a)["pending_inputs"] == 1


def test_active_investigation_stays_active(
    client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders
) -> None:
    client.patch(investigation_url, json={"status": "ACTIVE"}, headers=user_a)
    add_username(client, investigation_url, user_a, "alpha")
    assert client.post(f"{investigation_url}/process", headers=user_a).json()["investigation_status"] == "ACTIVE"


def test_summary_reflects_database_state(client: TestClient, investigation_url: str, user_a: AuthHeaders) -> None:
    empty = summary(client, investigation_url, user_a)
    assert empty == {
        "id": empty["id"],
        "name": "Case",
        "status": "DRAFT",
        "total_inputs": 0,
        "username_inputs": 0,
        "pending_inputs": 0,
        "ready_inputs": 0,
        "failed_inputs": 0,
        "processing_status": "NO_INPUTS",
    }
    add_username(client, investigation_url, user_a, "alpha")
    add_username(client, investigation_url, user_a, "bravo")
    pending = summary(client, investigation_url, user_a)
    assert (pending["total_inputs"], pending["username_inputs"], pending["pending_inputs"]) == (2, 2, 2)
    assert pending["processing_status"] == "PENDING"

    client.post(f"{investigation_url}/process", headers=user_a)
    ready = summary(client, investigation_url, user_a)
    assert (ready["status"], ready["pending_inputs"], ready["ready_inputs"]) == ("ACTIVE", 0, 2)
    assert ready["processing_status"] == "READY"


def test_summary_of_missing_investigation_404(client: TestClient, user_a: AuthHeaders) -> None:
    assert client.get(f"{API}/investigations/999/summary", headers=user_a).status_code == 404
    assert client.post(f"{API}/investigations/999/process", headers=user_a).status_code == 404


def test_deleting_processed_investigation_cascades(
    client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders
) -> None:
    add_username(client, investigation_url, user_a, "alpha")
    client.post(f"{investigation_url}/process", headers=user_a)
    assert client.delete(investigation_url, headers=user_a).status_code == 204
    assert db.scalars(select(Investigation)).all() == []
