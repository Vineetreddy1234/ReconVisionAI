"""GET /dashboard: per-owner totals and recent investigations."""

from fastapi.testclient import TestClient

from tests.conftest import API, AuthHeaders
from tests.image_fixtures import blank_image

DASHBOARD = f"{API}/dashboard"


def create(client: TestClient, headers: AuthHeaders, name: str) -> int:
    return client.post(f"{API}/investigations", json={"name": name}, headers=headers).json()["id"]


def test_empty_dashboard(client: TestClient, user_a: AuthHeaders) -> None:
    body = client.get(DASHBOARD, headers=user_a).json()
    assert body == {
        "investigations": 0,
        "by_status": {"DRAFT": 0, "ACTIVE": 0, "COMPLETED": 0, "ARCHIVED": 0},
        "usernames": 0,
        "profiles_found": 0,
        "images": 0,
        "faces": 0,
        "recent": [],
    }


def test_dashboard_counts_only_the_owners_data(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    first = create(client, user_a, "First")
    second = create(client, user_a, "Second")
    client.patch(f"{API}/investigations/{second}", json={"status": "ACTIVE"}, headers=user_a)
    for name in ["alice", "bob"]:
        client.post(f"{API}/investigations/{first}/inputs", json={"input_type": "USERNAME", "input_value": name}, headers=user_a)
    client.post(f"{API}/investigations/{first}/images", files={"file": ("a.png", blank_image(), "image/png")}, headers=user_a)

    other = create(client, user_b, "Not mine")  # never counted for user_a
    client.post(f"{API}/investigations/{other}/inputs", json={"input_type": "USERNAME", "input_value": "carol"}, headers=user_b)

    body = client.get(DASHBOARD, headers=user_a).json()
    assert body["investigations"] == 2
    assert body["by_status"] == {"DRAFT": 1, "ACTIVE": 1, "COMPLETED": 0, "ARCHIVED": 0}
    assert (body["usernames"], body["images"], body["faces"]) == (2, 1, 0)
    assert {item["name"] for item in body["recent"]} == {"First", "Second"}


def test_recent_is_capped_and_newest_first(client: TestClient, user_a: AuthHeaders) -> None:
    ids = [create(client, user_a, f"Case {n}") for n in range(7)]
    recent = [item["id"] for item in client.get(DASHBOARD, headers=user_a).json()["recent"]]
    assert recent == list(reversed(ids))[:5]


def test_dashboard_requires_sign_in(client: TestClient) -> None:
    assert client.get(DASHBOARD).status_code == 401
