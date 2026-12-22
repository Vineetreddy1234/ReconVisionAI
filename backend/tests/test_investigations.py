from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Investigation, InvestigationInput, User
from tests.conftest import API, AuthHeaders

INVESTIGATIONS = f"{API}/investigations"


def create(client: TestClient, headers: AuthHeaders, name: str = "Test Investigation", **extra: object) -> dict:
    response = client.post(INVESTIGATIONS, json={"name": name, **extra}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_investigation_defaults(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    body = create(client, user_a, description="Initial investigation")
    assert body["status"] == "DRAFT"
    assert body["description"] == "Initial investigation"
    assert body["created_at"] and body["updated_at"]
    assert body["completed_at"] is None
    assert "owner_id" not in body

    owner = db.scalars(select(User).where(User.email == "user.a@example.com")).one()
    assert db.get(Investigation, body["id"]).owner_id == owner.id


@pytest.mark.parametrize("field", ["owner_id", "status", "created_at", "id"])
def test_create_rejects_server_assigned_fields(client: TestClient, user_a: AuthHeaders, field: str) -> None:
    response = client.post(INVESTIGATIONS, json={"name": "X", field: 2}, headers=user_a)
    assert response.status_code == 422


@pytest.mark.parametrize("name", ["", "   ", "x" * 201])
def test_create_validates_name(client: TestClient, user_a: AuthHeaders, name: str) -> None:
    assert client.post(INVESTIGATIONS, json={"name": name}, headers=user_a).status_code == 422


def test_timestamps_are_utc(client: TestClient, user_a: AuthHeaders) -> None:
    body = create(client, user_a)
    assert datetime.fromisoformat(body["created_at"]).utcoffset().total_seconds() == 0


def test_list_investigations(client: TestClient, user_a: AuthHeaders) -> None:
    first = create(client, user_a, name="First")
    second = create(client, user_a, name="Second")
    body = client.get(INVESTIGATIONS, headers=user_a).json()
    assert body["total"] == 2
    assert {item["id"] for item in body["items"]} == {first["id"], second["id"]}
    assert body["limit"] == 50 and body["offset"] == 0


def test_list_pagination(client: TestClient, user_a: AuthHeaders) -> None:
    for index in range(3):
        create(client, user_a, name=f"Case {index}")
    page = client.get(INVESTIGATIONS, params={"limit": 2, "offset": 2}, headers=user_a).json()
    assert page["total"] == 3 and len(page["items"]) == 1
    assert client.get(INVESTIGATIONS, params={"limit": 0}, headers=user_a).status_code == 422
    assert client.get(INVESTIGATIONS, params={"limit": 101}, headers=user_a).status_code == 422


def test_get_investigation(client: TestClient, user_a: AuthHeaders) -> None:
    created = create(client, user_a)
    response = client.get(f"{INVESTIGATIONS}/{created['id']}", headers=user_a)
    assert response.status_code == 200
    assert response.json() == created


def test_get_missing_investigation_404(client: TestClient, user_a: AuthHeaders) -> None:
    response = client.get(f"{INVESTIGATIONS}/999", headers=user_a)
    assert response.status_code == 404
    assert response.json() == {"detail": "Investigation not found"}


def test_update_investigation(client: TestClient, user_a: AuthHeaders) -> None:
    created = create(client, user_a)
    response = client.patch(
        f"{INVESTIGATIONS}/{created['id']}",
        json={"name": "Renamed", "description": "Updated", "status": "ACTIVE"},
        headers=user_a,
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["description"], body["status"]) == ("Renamed", "Updated", "ACTIVE")
    assert body["created_at"] == created["created_at"]
    assert datetime.fromisoformat(body["updated_at"]) > datetime.fromisoformat(created["updated_at"])


def test_partial_update_and_clear_description(client: TestClient, user_a: AuthHeaders) -> None:
    created = create(client, user_a, description="Something")
    url = f"{INVESTIGATIONS}/{created['id']}"
    assert client.patch(url, json={"status": "ACTIVE"}, headers=user_a).json()["name"] == "Test Investigation"
    assert client.patch(url, json={"description": None}, headers=user_a).json()["description"] is None


def test_completed_at_follows_status(client: TestClient, user_a: AuthHeaders) -> None:
    url = f"{INVESTIGATIONS}/{create(client, user_a)['id']}"
    completed = client.patch(url, json={"status": "COMPLETED"}, headers=user_a).json()
    assert completed["completed_at"] is not None
    archived = client.patch(url, json={"status": "ARCHIVED"}, headers=user_a).json()
    assert archived["completed_at"] == completed["completed_at"]
    assert client.patch(url, json={"status": "ACTIVE"}, headers=user_a).json()["completed_at"] is None


@pytest.mark.parametrize(
    "payload",
    [{"status": "BOGUS"}, {"status": None}, {"name": None}, {"name": ""}, {"owner_id": 2}, {"created_at": "2020-01-01"}],
)
def test_update_rejects_invalid_or_protected_fields(client: TestClient, user_a: AuthHeaders, payload: dict) -> None:
    created = create(client, user_a)
    assert client.patch(f"{INVESTIGATIONS}/{created['id']}", json=payload, headers=user_a).status_code == 422


def test_delete_investigation_cascades(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    created = create(client, user_a)
    url = f"{INVESTIGATIONS}/{created['id']}"
    client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": "octocat"}, headers=user_a)

    response = client.delete(url, headers=user_a)
    assert response.status_code == 204
    assert client.get(url, headers=user_a).status_code == 404
    assert db.scalars(select(InvestigationInput)).all() == []
    assert client.delete(url, headers=user_a).status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", ""), ("post", ""), ("get", "/1"), ("patch", "/1"), ("delete", "/1"), ("get", "/1/inputs")],
)
def test_investigation_routes_require_auth(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, f"{INVESTIGATIONS}{path}", json={"name": "x"})
    assert response.status_code == 401
