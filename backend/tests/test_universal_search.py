import json

import httpx2 as httpx

from app.osint.connectors.social import FacebookConnector, InstagramConnector, XConnector
from app.osint.engine import OsintEngine, get_osint_engine
from app.osint.registry import ConnectorRegistry, all_connectors
from tests.osint_fakes import public_resolver


def _serpapi_client(payload: dict) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "serpapi.com":
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_registry_includes_all_social_and_dev_platforms() -> None:
    keys = {c.key for c in all_connectors()}
    assert {"github", "linkedin", "instagram", "facebook", "x", "gitlab", "reddit", "codeberg", "devto", "keybase"} <= keys


def test_social_connectors_parse_indexed_profiles_and_ignore_posts() -> None:
    ig = InstagramConnector()
    fb = FacebookConnector()
    x = XConnector()

    ig_match = ig.parse(
        {"link": "https://www.instagram.com/vineet_reddyy/", "title": "Vineet Reddy (@vineet_reddyy) • Instagram", "snippet": "Engineer"},
        "vineet_reddyy",
    )
    ig_post = ig.parse({"link": "https://www.instagram.com/p/ABC123/", "title": "Post"}, "vineet_reddyy")
    assert ig_match is not None and ig_match.username == "vineet_reddyy"
    assert ig_post is None

    fb_match = fb.parse(
        {"link": "https://www.facebook.com/vineet.reddyy", "title": "Vineet Reddy | Facebook", "snippet": "Bio"},
        "vineet.reddyy",
    )
    fb_group = fb.parse({"link": "https://www.facebook.com/groups/12345", "title": "Group"}, "vineet.reddyy")
    assert fb_match is not None and fb_match.username == "vineet.reddyy"
    assert fb_group is None

    x_match = x.parse(
        {"link": "https://x.com/vineet_reddyy", "title": "Vineet Reddy (@vineet_reddyy) / X", "snippet": "OSINT"},
        "vineet_reddyy",
    )
    x_explore = x.parse({"link": "https://x.com/explore", "title": "Explore"}, "vineet_reddyy")
    assert x_match is not None and x_match.username == "vineet_reddyy"
    assert x_explore is None


def test_platforms_and_universal_search_deduplicates_and_reports_unavailable(client, user_a, monkeypatch) -> None:
    monkeypatch.setenv("SERPAPI_API_KEY", "")
    from app.core.config import get_settings

    get_settings.cache_clear()

    platforms_res = client.get("/api/v1/platforms", headers=user_a)
    assert platforms_res.status_code == 200
    assert platforms_res.json()["total"] >= 10

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com" and request.url.path == "/users/vineet_reddyy":
            return httpx.Response(
                200,
                json={
                    "login": "vineet_reddyy",
                    "html_url": "https://github.com/vineet_reddyy",
                    "name": "Vineet Reddy",
                    "bio": "Security researcher",
                },
            )
        if request.url.host == "api.github.com" and request.url.path == "/search/users":
            # Duplicate similar URL (different trailing slash) + one unique similar account
            return httpx.Response(
                200,
                json={
                    "items": [
                        {"login": "vineet_reddyy_dev", "html_url": "https://github.com/vineet_reddyy_dev"},
                        {"login": "vineet_reddyy_dev", "html_url": "https://github.com/vineet_reddyy_dev/"},
                    ]
                },
            )
        if request.url.host == "www.reddit.com":
            return httpx.Response(403, text="Forbidden")
        return httpx.Response(404)

    def override_engine() -> OsintEngine:
        return OsintEngine(
            registry=ConnectorRegistry(all_connectors()),
            client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)),
            resolver=public_resolver,
        )

    client.app.dependency_overrides[get_osint_engine] = override_engine
    try:
        res = client.post(
            "/api/v1/universal-search",
            headers=user_a,
            json={"username": "vineet_reddyy", "connectors": ["github", "reddit", "instagram"]},
        )
    finally:
        client.app.dependency_overrides.pop(get_osint_engine, None)
        get_settings.cache_clear()

    assert res.status_code == 200
    body = res.json()
    assert body["username"] == "vineet_reddyy"
    assert body["found_count"] == 1
    assert body["unavailable_count"] == 2  # reddit (403 -> UNAVAILABLE) + instagram (no SERPAPI_API_KEY -> UNAVAILABLE)
    assert body["not_found_count"] == 0
    assert len(body["profiles"]) == 1
    statuses = {s["connector"]: s["status"] for s in body["platform_statuses"]}
    assert statuses == {"github": "FOUND", "reddit": "UNAVAILABLE", "instagram": "UNAVAILABLE"}


def test_universal_search_removes_duplicate_canonical_urls() -> None:
    from app.osint.models import CheckOutcome, CheckResult, ProfileCandidate
    from app.services.universal_search_service import run_universal_search

    class FakeEngine:
        def run(self, targets, connectors):
            return [
                CheckResult(
                    input_id=0,
                    username="vineet_reddyy",
                    connector="github",
                    outcome=CheckOutcome.FOUND,
                    duration_ms=10,
                    candidates=(
                        ProfileCandidate("vineet_reddyy", "https://github.com/vineet_reddyy", "github_user_api"),
                        ProfileCandidate("vineet_reddyy", "https://github.com/vineet_reddyy/", "github_search"),
                    ),
                )
            ]

    res = run_universal_search("@vineet_reddyy", FakeEngine(), ["github"])  # type: ignore[arg-type]
    assert res.username == "vineet_reddyy"
    assert res.duplicates_removed == 1
    assert len(res.profiles) == 1
