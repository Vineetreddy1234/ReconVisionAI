from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InvestigationInput
from tests.conftest import API, AuthHeaders


@pytest.fixture
def inputs_url(client: TestClient, user_a: AuthHeaders) -> str:
    investigation_id = client.post(f"{API}/investigations", json={"name": "Case"}, headers=user_a).json()["id"]
    return f"{API}/investigations/{investigation_id}/inputs"


def add(client: TestClient, url: str, headers: AuthHeaders, value: str, input_type: str = "USERNAME", **extra: object):
    return client.post(url, json={"input_type": input_type, "input_value": value, **extra}, headers=headers)


def test_add_username_input(client: TestClient, inputs_url: str, user_a: AuthHeaders) -> None:
    response = add(client, inputs_url, user_a, "  Demo_Username  ")
    assert response.status_code == 201
    body = response.json()
    assert body["input_type"] == "USERNAME"
    assert body["input_value"] == "demo_username"  # trimmed + canonical lower case
    assert body["status"] == "PENDING"
    assert body["processed_at"] is None
    assert set(body) == {"id", "input_type", "input_value", "status", "created_at", "processed_at"}


def test_list_inputs(client: TestClient, inputs_url: str, user_a: AuthHeaders) -> None:
    add(client, inputs_url, user_a, "first.user")
    add(client, inputs_url, user_a, "second-user")
    body = client.get(inputs_url, headers=user_a).json()
    assert [item["input_value"] for item in body] == ["first.user", "second-user"]
    assert {item["status"] for item in body} == {"PENDING"}


def test_delete_input(client: TestClient, inputs_url: str, user_a: AuthHeaders) -> None:
    input_id = add(client, inputs_url, user_a, "octocat").json()["id"]
    assert client.delete(f"{inputs_url}/{input_id}", headers=user_a).status_code == 204
    assert client.get(inputs_url, headers=user_a).json() == []
    assert client.delete(f"{inputs_url}/{input_id}", headers=user_a).status_code == 404


@pytest.mark.parametrize("variant", ["john_doe", "John_Doe", "JOHN_DOE", "  john_doe "])
def test_case_variants_are_one_logical_input(
    client: TestClient, db: Session, inputs_url: str, user_a: AuthHeaders, variant: str
) -> None:
    assert add(client, inputs_url, user_a, "john_doe").status_code == 201
    response = add(client, inputs_url, user_a, variant)
    assert response.status_code == 409
    assert response.json() == {"detail": "This username has already been added to this investigation"}
    assert len(db.scalars(select(InvestigationInput)).all()) == 1


def test_same_username_allowed_in_different_investigations(
    client: TestClient, inputs_url: str, user_a: AuthHeaders
) -> None:
    other = client.post(f"{API}/investigations", json={"name": "Other"}, headers=user_a).json()["id"]
    add(client, inputs_url, user_a, "john_doe")
    assert add(client, f"{API}/investigations/{other}/inputs", user_a, "John_Doe").status_code == 201


def test_deleted_username_can_be_added_again(client: TestClient, inputs_url: str, user_a: AuthHeaders) -> None:
    input_id = add(client, inputs_url, user_a, "john_doe").json()["id"]
    client.delete(f"{inputs_url}/{input_id}", headers=user_a)
    assert add(client, inputs_url, user_a, "john_doe").status_code == 201


@pytest.mark.parametrize(("value", "message"), [("", "Username is required"), ("   ", "Username is required"), ("x" * 101, "at most 100")])
def test_empty_or_oversized_username_rejected(
    client: TestClient, inputs_url: str, user_a: AuthHeaders, value: str, message: str
) -> None:
    response = add(client, inputs_url, user_a, value)
    assert response.status_code == 422
    assert message in response.json()["detail"][0]["msg"]


@pytest.mark.parametrize(
    "value",
    ["john doe", "john/doe", "https://example.com", "john;test", "<john>", "john@doe", "a;rm -rf /", "../etc/passwd",
     "$(whoami)", "admin'--", "john\ndoe"],
)
def test_invalid_usernames_rejected_with_clean_message(
    client: TestClient, inputs_url: str, user_a: AuthHeaders, value: str
) -> None:
    response = add(client, inputs_url, user_a, value)
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error == {
        "loc": ["body", "input_value"],
        "msg": "Username may only contain letters, digits, '.', '_' and '-'",
        "type": "username_invalid",
    }
    assert value not in response.text


@pytest.mark.parametrize("input_type", ["IMAGE", "EMAIL", "", "username"])
def test_unsupported_input_type_rejected(
    client: TestClient, inputs_url: str, user_a: AuthHeaders, input_type: str
) -> None:
    assert add(client, inputs_url, user_a, "octocat", input_type=input_type).status_code == 422


@pytest.mark.parametrize("field", [{"status": "READY"}, {"processed_at": "2026-01-01T00:00:00Z"}, {"investigation_id": 9}])
def test_client_cannot_set_server_owned_input_fields(
    client: TestClient, inputs_url: str, user_a: AuthHeaders, field: dict
) -> None:
    assert add(client, inputs_url, user_a, "octocat", **field).status_code == 422


def test_input_status_has_no_update_route(client: TestClient, inputs_url: str, user_a: AuthHeaders) -> None:
    input_id = add(client, inputs_url, user_a, "octocat").json()["id"]
    response = client.patch(f"{inputs_url}/{input_id}", json={"status": "READY"}, headers=user_a)
    assert response.status_code == 405
    assert client.get(inputs_url, headers=user_a).json()[0]["status"] == "PENDING"


def test_inputs_on_missing_investigation_404(client: TestClient, user_a: AuthHeaders) -> None:
    assert add(client, f"{API}/investigations/999/inputs", user_a, "octocat").status_code == 404


def test_adding_input_touches_investigation(client: TestClient, inputs_url: str, user_a: AuthHeaders) -> None:
    investigation_url = inputs_url.removesuffix("/inputs")
    before = client.get(investigation_url, headers=user_a).json()["updated_at"]
    add(client, inputs_url, user_a, "octocat")
    after = client.get(investigation_url, headers=user_a).json()["updated_at"]
    assert datetime.fromisoformat(after) > datetime.fromisoformat(before)
