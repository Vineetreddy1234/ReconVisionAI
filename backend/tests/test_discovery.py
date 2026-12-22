"""Discovery through the real API, with the internet replaced by FakeWeb."""

import logging
from collections.abc import Iterator

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.seed import seed_sources
from app.main import app
from app.models import DiscoveryCheck, Profile, Source
from app.osint.engine import get_osint_engine
from app.services import osint_service
from tests.conftest import API, AuthHeaders
from tests.osint_fakes import (
    NOT_FOUND,
    FakeWeb,
    codeberg_url,
    github_url,
    github_user,
    gitlab_url,
    gitlab_user,
    json_response,
    reddit_url,
    reddit_user,
    route_all_not_found,
)


@pytest.fixture
def web(client: TestClient, db: Session) -> Iterator[FakeWeb]:
    seed_sources(db)
    fake = FakeWeb()
    app.dependency_overrides[get_osint_engine] = fake.engine
    yield fake
    app.dependency_overrides.pop(get_osint_engine, None)


@pytest.fixture
def investigation_url(client: TestClient, user_a: AuthHeaders) -> str:
    investigation_id = client.post(f"{API}/investigations", json={"name": "OSINT case"}, headers=user_a).json()["id"]
    return f"{API}/investigations/{investigation_id}"


def add_username(client: TestClient, url: str, headers: AuthHeaders, username: str) -> int:
    response = client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": username}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def route_john(web: FakeWeb, *, reddit=None) -> None:
    web.route(github_url("john_doe"), github_user("John_Doe", name="John Doe", location="Chennai", blog="https://jd.dev"))
    web.route(gitlab_url("john_doe"), json_response(200, []))
    web.route(reddit_url("john_doe"), reddit if reddit is not None else reddit_user("john_doe"))
    web.route(codeberg_url("john_doe"), NOT_FOUND)


def discover(client: TestClient, url: str, headers: AuthHeaders) -> dict:
    response = client.post(f"{url}/discover", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# --- Discovery runs ---------------------------------------------------------------------------------


def test_discover_one_username(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    body = discover(client, investigation_url, user_a)
    assert body["status"] == "COMPLETED"
    assert body["investigation_status"] == "ACTIVE"
    assert (body["usernames_processed"], body["connectors_run"], body["checks_run"]) == (1, 4, 4)
    assert (body["found"], body["not_found"], body["failed"]) == (2, 2, 0)
    assert (body["new_profiles"], body["updated_profiles"]) == (2, 0)
    assert {(r["platform"], r["outcome"]) for r in body["results"]} == {
        ("GitHub", "FOUND"), ("GitLab", "NOT_FOUND"), ("Reddit", "FOUND"), ("Codeberg", "NOT_FOUND"),
    }  # fmt: skip
    assert web.unrouted == []
    [item] = client.get(f"{investigation_url}/inputs", headers=user_a).json()
    assert (item["status"], item["processed_at"] is not None) == ("READY", True)


def test_profiles_are_persisted_with_provenance(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    input_id = add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    discover(client, investigation_url, user_a)
    page = client.get(f"{investigation_url}/profiles", headers=user_a).json()
    assert page["total"] == 2
    github = next(p for p in page["items"] if p["connector"] == "github")
    assert github["platform"] == "GitHub"
    assert github["source"]["name"] == "GitHub"
    assert github["profile_url"] == "https://github.com/john_doe"  # canonical form
    assert (github["username"], github["display_name"], github["location"]) == ("John_Doe", "John Doe", "Chennai")
    assert github["website_url"] == "https://jd.dev"
    assert (github["searched_username"], github["input_id"]) == ("john_doe", input_id)
    assert github["discovery_method"] == "github_users_api"
    assert github["discovered_at"] and github["last_seen_at"]
    detail = client.get(f"{investigation_url}/profiles/{github['id']}", headers=user_a).json()
    assert detail["public_metadata"]["discovery_method"] == "github_users_api"
    # Seeded source rows were reused, not duplicated.
    assert db.scalar(select(func.count()).select_from(Source)) == 5


def test_multiple_usernames(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    add_username(client, investigation_url, user_a, "jane")
    route_john(web)
    route_all_not_found(web, "jane").route(gitlab_url("jane"), gitlab_user("jane"))
    body = discover(client, investigation_url, user_a)
    assert (body["usernames_processed"], body["checks_run"], body["found"]) == (2, 8, 3)
    jane_input = next(i for i in client.get(f"{investigation_url}/inputs", headers=user_a).json() if i["input_value"] == "jane")
    jane_profiles = client.get(f"{investigation_url}/profiles", params={"input_id": jane_input["id"]}, headers=user_a).json()
    assert [p["profile_url"] for p in jane_profiles["items"]] == ["https://gitlab.com/jane"]


def test_repeat_discovery_updates_instead_of_duplicating(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    discover(client, investigation_url, user_a)
    first = {p.profile_url: (p.id, p.discovered_at, p.last_seen_at) for p in db.scalars(select(Profile))}

    route_john(web)
    web.route(github_url("john_doe"), github_user("JOHN_DOE", name="Renamed"))  # same profile, new casing/data
    second = discover(client, investigation_url, user_a)
    assert (second["new_profiles"], second["updated_profiles"]) == (0, 2)
    db.expire_all()
    profiles = {p.profile_url: p for p in db.scalars(select(Profile))}
    assert set(profiles) == set(first)
    github = profiles["https://github.com/john_doe"]
    assert (github.id, github.discovered_at) == first["https://github.com/john_doe"][:2]
    assert github.last_seen_at > first["https://github.com/john_doe"][2]
    assert github.display_name == "Renamed"
    assert db.scalar(select(func.count()).select_from(DiscoveryCheck)) == 4  # latest result per connector


def test_partial_failure_keeps_successful_results(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web, reddit=httpx.Response(429))
    web.route(codeberg_url("john_doe"), httpx.ConnectTimeout("slow"))
    body = discover(client, investigation_url, user_a)
    assert body["status"] == "PARTIAL"
    assert (body["found"], body["not_found"], body["failed"]) == (1, 1, 2)
    failures = {r["platform"]: r["failure_reason"] for r in body["results"] if r["outcome"] == "FAILED"}
    assert failures == {"Reddit": "RATE_LIMITED", "Codeberg": "TIMEOUT"}
    assert client.get(f"{investigation_url}/profiles", headers=user_a).json()["total"] == 1
    assert client.get(f"{investigation_url}/inputs", headers=user_a).json()[0]["status"] == "READY"
    assert "Traceback" not in str(body)


def test_all_sources_failing_marks_username_failed(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    for url in (github_url, gitlab_url, reddit_url, codeberg_url):
        web.route(url("john_doe"), httpx.Response(503))
    body = discover(client, investigation_url, user_a)
    assert (body["status"], body["failed"], body["new_profiles"]) == ("FAILED", 4, 0)
    assert client.get(f"{investigation_url}/inputs", headers=user_a).json()[0]["status"] == "FAILED"
    assert client.get(f"{investigation_url}/summary", headers=user_a).json()["failed_inputs"] == 1

    route_john(web)  # sources recover: a retry turns the username READY again
    assert discover(client, investigation_url, user_a)["status"] == "COMPLETED"
    assert client.get(f"{investigation_url}/inputs", headers=user_a).json()[0]["status"] == "READY"


def test_nothing_found_creates_no_profiles(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "ghost")
    route_all_not_found(web, "ghost")
    body = discover(client, investigation_url, user_a)
    assert (body["status"], body["found"], body["not_found"]) == ("COMPLETED", 0, 4)
    assert db.scalars(select(Profile)).all() == []


def test_discovery_without_usernames_conflicts(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    response = client.post(f"{investigation_url}/discover", headers=user_a)
    assert (response.status_code, response.json()) == (409, {"detail": "Add at least one username before running discovery"})
    assert web.requests == []


@pytest.mark.parametrize("status", ["COMPLETED", "ARCHIVED"])
def test_closed_investigation_cannot_run_discovery(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders, status: str) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    client.patch(investigation_url, json={"status": status}, headers=user_a)
    assert client.post(f"{investigation_url}/discover", headers=user_a).status_code == 409
    assert web.requests == []


def test_concurrent_run_for_same_investigation_conflicts(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    investigation_id = int(investigation_url.rsplit("/", 1)[1])
    osint_service.discovery_guard._running.add(investigation_id)
    try:
        response = client.post(f"{investigation_url}/discover", headers=user_a)
        assert (response.status_code, response.json()["detail"]) == (409, "Discovery is already running for this investigation")
        assert client.get(f"{investigation_url}/discovery", headers=user_a).json()["status"] == "RUNNING"
    finally:
        osint_service.discovery_guard._running.discard(investigation_id)


def test_inactive_sources_are_skipped(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    for name in ("Reddit", "Generic Website"):
        db.scalars(select(Source).where(Source.name == name)).one().is_active = False
    db.commit()
    body = discover(client, investigation_url, user_a)
    assert {r["connector"] for r in body["results"]} == {"github", "gitlab"}


def test_all_sources_inactive_conflicts(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    for source in db.scalars(select(Source)):
        source.is_active = False
    db.commit()
    assert client.post(f"{investigation_url}/discover", headers=user_a).json() == {"detail": "No OSINT sources are enabled"}


def test_missing_source_rows_are_created_once(client: TestClient, db: Session, investigation_url: str, user_a: AuthHeaders) -> None:
    fake = FakeWeb()
    route_john(fake)
    app.dependency_overrides[get_osint_engine] = lambda: fake.engine(["github"])
    try:
        add_username(client, investigation_url, user_a, "john_doe")
        discover(client, investigation_url, user_a)
        discover(client, investigation_url, user_a)
    finally:
        app.dependency_overrides.pop(get_osint_engine, None)
    assert [s.name for s in db.scalars(select(Source))] == ["GitHub"]


def test_removing_a_username_removes_its_results(client: TestClient, db: Session, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    input_id = add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    discover(client, investigation_url, user_a)
    client.delete(f"{investigation_url}/inputs/{input_id}", headers=user_a)
    assert client.get(f"{investigation_url}/profiles", headers=user_a).json()["total"] == 0
    assert db.scalars(select(DiscoveryCheck)).all() == []


def test_logs_record_checks_without_usernames(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders, caplog: pytest.LogCaptureFixture) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web, reddit=httpx.Response(429))
    with caplog.at_level(logging.INFO, logger="app.osint"):
        discover(client, investigation_url, user_a)
    lines = [r.getMessage() for r in caplog.records if r.name == "app.osint"]
    assert len(lines) == 4
    assert any("connector=reddit outcome=FAILED reason=RATE_LIMITED" in line for line in lines)
    assert all("john_doe" not in line and "Bearer" not in line for line in lines)


# --- Status and profile reads -------------------------------------------------------------------------


def test_discovery_status_before_and_after(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    before = client.get(f"{investigation_url}/discovery", headers=user_a).json()
    assert (before["status"], before["username_inputs"], before["searched_inputs"], before["last_discovered_at"]) == ("NOT_RUN", 1, 0, None)
    assert before["checks"] == [] and before["connectors"] == []

    route_john(web, reddit=httpx.Response(403))
    discover(client, investigation_url, user_a)
    after = client.get(f"{investigation_url}/discovery", headers=user_a).json()
    assert (after["status"], after["searched_inputs"], after["profiles_found"]) == ("PARTIAL", 1, 1)
    assert (after["found"], after["not_found"], after["failed"]) == (1, 2, 1)
    assert after["last_discovered_at"] is not None
    reddit = next(c for c in after["checks"] if c["connector"] == "reddit")
    assert (reddit["username"], reddit["outcome"], reddit["failure_reason"]) == ("john_doe", "FAILED", "ACCESS_DENIED")
    assert {c["connector"]: (c["found"], c["not_found"], c["failed"]) for c in after["connectors"]} == {
        "codeberg": (0, 1, 0), "github": (1, 0, 0), "gitlab": (0, 1, 0), "reddit": (0, 0, 1),
    }  # fmt: skip


def test_profile_list_filters_and_pagination(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    discover(client, investigation_url, user_a)
    url = f"{investigation_url}/profiles"
    assert [p["connector"] for p in client.get(url, params={"connector": "reddit"}, headers=user_a).json()["items"]] == ["reddit"]
    page = client.get(url, params={"limit": 1, "offset": 1}, headers=user_a).json()
    assert (page["total"], len(page["items"]), page["limit"], page["offset"]) == (2, 1, 1, 1)
    assert client.get(url, params={"limit": 101}, headers=user_a).status_code == 422


def test_missing_profile_404(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    assert client.get(f"{investigation_url}/profiles/999", headers=user_a).json() == {"detail": "Profile not found"}


# --- Security -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path"), [("post", "/discover"), ("get", "/discovery"), ("get", "/profiles"), ("get", "/profiles/1")])
def test_osint_routes_require_auth(client: TestClient, web: FakeWeb, investigation_url: str, method: str, path: str) -> None:
    assert client.request(method, f"{investigation_url}{path}").status_code == 401
    assert web.requests == []


def test_other_user_cannot_touch_discovery_or_profiles(
    client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    discover(client, investigation_url, user_a)
    profile_id = client.get(f"{investigation_url}/profiles", headers=user_a).json()["items"][0]["id"]
    requests_before = len(web.requests)

    for method, path in [("post", "/discover"), ("get", "/discovery"), ("get", "/profiles"), ("get", f"/profiles/{profile_id}")]:
        response = client.request(method, f"{investigation_url}{path}", headers=user_b)
        assert (response.status_code, response.json()) == (404, {"detail": "Investigation not found"}), path
    assert len(web.requests) == requests_before  # B triggered no outbound requests

    # B's own investigation id does not unlock A's profile id either.
    own = client.post(f"{API}/investigations", json={"name": "B"}, headers=user_b).json()["id"]
    response = client.get(f"{API}/investigations/{own}/profiles/{profile_id}", headers=user_b)
    assert (response.status_code, response.json()) == (404, {"detail": "Profile not found"})


def test_frontend_cannot_choose_the_destination(client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web)
    response = client.post(f"{investigation_url}/discover", json={"url": "http://127.0.0.1/admin"}, headers=user_a)
    assert response.status_code == 200  # the body is ignored: destinations come only from connectors
    assert {r.url.host for r in web.requests} <= {"api.github.com", "gitlab.com", "www.reddit.com", "codeberg.org"}


def test_status_hides_results_from_sources_switched_off_later(
    client: TestClient, web: FakeWeb, investigation_url: str, user_a: AuthHeaders
) -> None:
    add_username(client, investigation_url, user_a, "john_doe")
    route_john(web, reddit=httpx.Response(403))
    discover(client, investigation_url, user_a)
    assert "reddit" in {c["connector"] for c in client.get(f"{investigation_url}/discovery", headers=user_a).json()["checks"]}

    app.dependency_overrides[get_osint_engine] = lambda: web.engine(enabled=["github"])  # reddit switched off
    shown = client.get(f"{investigation_url}/discovery", headers=user_a).json()
    assert {c["connector"] for c in shown["checks"]} == {"github"}
    assert {c["connector"] for c in shown["connectors"]} == {"github"}
