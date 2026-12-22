"""LinkedIn through web search (SerpApi), with the internet replaced by FakeWeb."""

import asyncio
from collections.abc import Iterator
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import seed_sources
from app.main import app
from app.osint.connectors.linkedin import LinkedInConnector, search_query
from app.osint.engine import get_osint_engine
from app.osint.exceptions import ConnectorError
from app.osint.models import FailureReason
from tests.conftest import API, AuthHeaders
from tests.osint_fakes import FakeWeb, json_response

KEY = "test-serpapi-key"
THUMB = "https://serpapi.com/searches/abc/images/1.jpeg"


def search_url(username: str, start: int = 0) -> str:
    params: dict[str, object] = {"engine": "google", "q": search_query(username), "as_sitesearch": "linkedin.com/in"}
    if start:
        params["start"] = start
    params["api_key"] = KEY
    return f"https://serpapi.com/search.json?{urlencode(params)}"


RESULTS = {
    "organic_results": [
        {"link": "https://in.linkedin.com/in/daman-reddy-27b833265", "title": "Daman Reddy - Software Engineer - Acme | LinkedIn",
         "snippet": "Hyderabad · Software Engineer at Acme", "thumbnail": THUMB},
        {"link": "https://www.linkedin.com/in/daman/", "title": "Daman Singh - Designer | LinkedIn", "snippet": "Delhi"},
        {"link": "https://www.linkedin.com/company/acme", "title": "Acme | LinkedIn"},  # not a profile: ignored
        {"link": "https://in.linkedin.com/in/daman-reddy-27b833265/", "title": "duplicate"},  # same profile: once
        {"link": "https://evil.example/in/daman", "title": "not LinkedIn"},
    ]
}


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(get_settings(), "serpapi_api_key", KEY)
    return KEY


def discover(web: FakeWeb, username: str):
    async def run():
        async with web.client() as client:
            return await LinkedInConnector().discover_username(username, web.fetcher(client))

    return asyncio.run(run())


# --- Connector ---------------------------------------------------------------------------------------


def test_profiles_are_read_from_search_results(key: str) -> None:
    web = FakeWeb().route(search_url("daman"), json_response(200, RESULTS))
    web.route(THUMB, json_response(200, {}))  # any bytes: the photo is attached as-is
    found = discover(web, "daman")
    assert [(c.username, c.discovery_method, c.profile_url) for c in found] == [
        ("daman", "linkedin_search_exact", "https://www.linkedin.com/in/daman"),
        ("daman-reddy-27b833265", "linkedin_search_similar", "https://www.linkedin.com/in/daman-reddy-27b833265"),
    ]
    reddy = found[1]
    assert (reddy.display_name, reddy.public_metadata, reddy.bio) == (
        "Daman Reddy", {"headline": "Software Engineer - Acme"}, "Hyderabad · Software Engineer at Acme",
    )
    assert reddy.photo is not None and found[0].photo is None  # thumbnail only where the search engine had one
    assert web.unrouted == []


def test_thumbnails_only_from_image_hosts(key: str) -> None:
    results = {"organic_results": [{"link": "https://www.linkedin.com/in/daman", "title": "Daman", "thumbnail": "https://evil.example/x.jpg"}]}
    web = FakeWeb().route(search_url("daman"), json_response(200, results))
    assert discover(web, "daman")[0].photo is None
    assert all(request.url.host == "serpapi.com" for request in web.requests)


def test_no_results_is_not_found(key: str) -> None:
    web = FakeWeb().route(search_url("nobody"), json_response(200, {"error": "Google hasn't returned any results for this query."}))
    assert discover(web, "nobody") == []


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (json_response(401, {"error": "Invalid API key."}), FailureReason.ACCESS_DENIED),
        (json_response(429, {}), FailureReason.RATE_LIMITED),
        (json_response(200, {"error": "Your account has run out of searches."}), FailureReason.RATE_LIMITED),
    ],
)
def test_serpapi_failures(key: str, reply, reason: FailureReason) -> None:
    web = FakeWeb().route(search_url("daman"), reply)
    with pytest.raises(ConnectorError) as error:
        discover(web, "daman")
    assert error.value.reason is reason and KEY not in str(error.value)


def test_without_a_key_it_is_not_configured() -> None:
    assert not LinkedInConnector().is_configured()
    with pytest.raises(ConnectorError) as error:
        discover(FakeWeb(), "daman")
    assert error.value.reason is FailureReason.ACCESS_DENIED


# --- Choosing sources through the API ------------------------------------------------------------------


@pytest.fixture
def web(db: Session) -> Iterator[FakeWeb]:
    seed_sources(db)
    fake = FakeWeb()
    app.dependency_overrides[get_osint_engine] = lambda: fake.engine(enabled=["github", "linkedin"])
    yield fake
    app.dependency_overrides.pop(get_osint_engine, None)


def new_case(client: TestClient, headers: AuthHeaders, username: str = "daman") -> str:
    url = f"{API}/investigations/{client.post(f'{API}/investigations', json={'name': 'LinkedIn'}, headers=headers).json()['id']}"
    client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": username}, headers=headers)
    return url


def test_status_offers_linkedin_with_a_setup_hint(client: TestClient, web: FakeWeb, user_a: AuthHeaders) -> None:
    url = new_case(client, user_a)
    sources = {s["key"]: s for s in client.get(f"{url}/discovery", headers=user_a).json()["sources"]}
    assert sources["github"]["configured"] is True
    assert sources["linkedin"]["configured"] is False and "SERPAPI_API_KEY" in sources["linkedin"]["setup_hint"]


def test_choosing_linkedin_without_a_key_explains_how_to_set_it_up(client: TestClient, web: FakeWeb, user_a: AuthHeaders) -> None:
    url = new_case(client, user_a)
    response = client.post(f"{url}/discover", json={"connectors": ["linkedin"]}, headers=user_a)
    assert response.status_code == 409 and "SERPAPI_API_KEY" in response.json()["detail"]
    assert client.post(f"{url}/discover", json={"connectors": []}, headers=user_a).status_code == 409
    assert client.post(f"{url}/discover", json={"connectors": ["nope"]}, headers=user_a).status_code == 409


def test_search_only_the_chosen_source(client: TestClient, web: FakeWeb, user_a: AuthHeaders, key: str) -> None:
    url = new_case(client, user_a)
    web.route(search_url("daman"), json_response(200, RESULTS)).route(THUMB, json_response(200, {}))
    run = client.post(f"{url}/discover", json={"connectors": ["linkedin"]}, headers=user_a)
    assert run.status_code == 200, run.text
    assert {r["connector"] for r in run.json()["results"]} == {"linkedin"}  # GitHub was not searched
    assert not any("api.github.com" in str(request.url) for request in web.requests)

    profiles = client.get(f"{url}/profiles", headers=user_a).json()["items"]
    assert {(p["platform"], p["username"], p["match_type"]) for p in profiles} == {
        ("LinkedIn", "daman", "EXACT"),
        ("LinkedIn", "daman-reddy-27b833265", "SIMILAR"),
    }
    assert KEY not in run.text



def page_of(prefix: str, count: int) -> dict:
    return {"organic_results": [{"link": f"https://www.linkedin.com/in/{prefix}{n}", "title": f"P{n} | LinkedIn"} for n in range(count)]}


def test_up_to_20_results_take_a_second_page(key: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "linkedin_result_limit", 20)
    web = FakeWeb().route(search_url("daman"), json_response(200, page_of("daman-a", 10)))
    web.route(search_url("daman", start=10), json_response(200, page_of("daman-b", 10)))
    assert len(discover(web, "daman")) == 20 and len(web.requests) == 2


def test_default_is_one_search_of_10(key: str) -> None:
    web = FakeWeb().route(search_url("daman"), json_response(200, page_of("daman-a", 10)))
    assert len(discover(web, "daman")) == 10 and len(web.requests) == 1  # 1 SerpApi credit per username


def test_a_failing_second_page_keeps_the_first(key: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "linkedin_result_limit", 20)
    web = FakeWeb().route(search_url("daman"), json_response(200, page_of("daman-a", 10)))
    web.route(search_url("daman", start=10), json_response(200, {"error": "Your account has run out of searches."}))
    assert len(discover(web, "daman")) == 10



def test_search_query_includes_the_name_form() -> None:
    assert search_query("daman") == '"daman"'
    assert search_query("daman-reddy") == '"daman reddy" OR "daman-reddy"'
    assert search_query("daman.reddy_01") == '"daman reddy 01" OR "daman.reddy_01"'



def test_unrelated_people_are_dropped(key: str) -> None:
    results = {"organic_results": [
        {"link": "https://in.linkedin.com/in/daman-reddy-27b833265", "title": "Daman Reddy - AI Developer | LinkedIn"},
        {"link": "https://in.linkedin.com/in/dr-5227b334a", "title": "Daman Reddy | LinkedIn"},  # name matches
        {"link": "https://in.linkedin.com/in/bodi-sujan-75bb70307", "title": "Bodi Sujan - Analyst | LinkedIn"},
        {"link": "https://uk.linkedin.com/in/leslie-kara-9a68992b0", "title": "Leslie Kara | LinkedIn"},
    ]}
    web = FakeWeb().route(search_url("daman-reddy"), json_response(200, results))
    assert [c.username for c in discover(web, "daman-reddy")] == ["daman-reddy-27b833265", "dr-5227b334a"]


def test_a_new_run_replaces_results_from_sources_not_searched(client: TestClient, web: FakeWeb, user_a: AuthHeaders, key: str) -> None:
    url = new_case(client, user_a)
    web.route(search_url("daman"), json_response(200, RESULTS)).route(THUMB, json_response(200, {}))
    client.post(f"{url}/discover", json={"connectors": ["linkedin"]}, headers=user_a)
    assert client.post(f"{url}/discover", json={"connectors": ["github"]}, headers=user_a).status_code == 200
    checks = client.get(f"{url}/discovery", headers=user_a).json()["checks"]
    assert {c["connector"] for c in checks} == {"github"}  # the earlier LinkedIn result is no longer shown
