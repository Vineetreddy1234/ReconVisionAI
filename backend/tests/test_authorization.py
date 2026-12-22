"""Ownership is enforced by the API itself: User B cannot touch User A's data by guessing IDs."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Investigation, InvestigationInput
from tests.conftest import API, AuthHeaders

INVESTIGATIONS = f"{API}/investigations"
NOT_FOUND = {"detail": "Investigation not found"}


def create_investigation_a(client: TestClient, user_a: AuthHeaders) -> int:
    response = client.post(INVESTIGATIONS, json={"name": "Investigation A"}, headers=user_a)
    return response.json()["id"]


def test_owner_can_access_investigation(client: TestClient, user_a: AuthHeaders) -> None:
    investigation_id = create_investigation_a(client, user_a)
    assert client.get(f"{INVESTIGATIONS}/{investigation_id}", headers=user_a).status_code == 200


def test_other_user_cannot_get(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    investigation_id = create_investigation_a(client, user_a)
    response = client.get(f"{INVESTIGATIONS}/{investigation_id}", headers=user_b)
    # 404, identical to a non-existent id: existence of other users' investigations is not revealed.
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_other_user_cannot_patch(client: TestClient, db: Session, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    investigation_id = create_investigation_a(client, user_a)
    response = client.patch(f"{INVESTIGATIONS}/{investigation_id}", json={"name": "Hijacked"}, headers=user_b)
    assert response.status_code == 404
    assert db.get(Investigation, investigation_id).name == "Investigation A"


def test_other_user_cannot_delete(client: TestClient, db: Session, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    investigation_id = create_investigation_a(client, user_a)
    assert client.delete(f"{INVESTIGATIONS}/{investigation_id}", headers=user_b).status_code == 404
    assert db.get(Investigation, investigation_id) is not None


def test_list_only_shows_own_investigations(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    create_investigation_a(client, user_a)
    client.post(INVESTIGATIONS, json={"name": "Investigation B"}, headers=user_b)
    names_a = [item["name"] for item in client.get(INVESTIGATIONS, headers=user_a).json()["items"]]
    names_b = [item["name"] for item in client.get(INVESTIGATIONS, headers=user_b).json()["items"]]
    assert names_a == ["Investigation A"]
    assert names_b == ["Investigation B"]


def test_other_user_cannot_use_inputs(
    client: TestClient, db: Session, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    investigation_id = create_investigation_a(client, user_a)
    inputs_url = f"{INVESTIGATIONS}/{investigation_id}/inputs"
    input_id = client.post(
        inputs_url, json={"input_type": "USERNAME", "input_value": "octocat"}, headers=user_a
    ).json()["id"]

    assert client.get(inputs_url, headers=user_b).status_code == 404
    assert (
        client.post(inputs_url, json={"input_type": "USERNAME", "input_value": "x"}, headers=user_b).status_code
        == 404
    )
    assert client.delete(f"{inputs_url}/{input_id}", headers=user_b).status_code == 404
    assert db.get(InvestigationInput, input_id) is not None


def test_cannot_delete_input_through_own_investigation_id(
    client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    # B owns an investigation, and tries to delete A's input by pairing it with B's investigation id.
    investigation_a = create_investigation_a(client, user_a)
    input_a = client.post(
        f"{INVESTIGATIONS}/{investigation_a}/inputs",
        json={"input_type": "USERNAME", "input_value": "octocat"},
        headers=user_a,
    ).json()["id"]
    investigation_b = client.post(INVESTIGATIONS, json={"name": "B"}, headers=user_b).json()["id"]
    response = client.delete(f"{INVESTIGATIONS}/{investigation_b}/inputs/{input_a}", headers=user_b)
    assert response.status_code == 404
    assert len(client.get(f"{INVESTIGATIONS}/{investigation_a}/inputs", headers=user_a).json()) == 1


def test_other_user_cannot_process_or_read_summary(
    client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    investigation_id = create_investigation_a(client, user_a)
    url = f"{INVESTIGATIONS}/{investigation_id}"
    client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": "octocat"}, headers=user_a)

    for response in (client.post(f"{url}/process", headers=user_b), client.get(f"{url}/summary", headers=user_b)):
        assert response.status_code == 404
        assert response.json() == NOT_FOUND

    # Nothing changed for the owner.
    summary = client.get(f"{url}/summary", headers=user_a).json()
    assert (summary["status"], summary["pending_inputs"], summary["ready_inputs"]) == ("DRAFT", 1, 0)
