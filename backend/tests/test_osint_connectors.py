"""Connector contract: found / not found / every failure kind, with no invented fields."""

import asyncio

import httpx2 as httpx
import pytest

from app.osint.connectors.generic import GenericSiteConfig, GenericSiteConnector
from app.osint.connectors.github import GitHubConnector
from app.osint.connectors.gitlab import GitLabConnector
from app.osint.connectors.reddit import RedditConnector
from app.osint.exceptions import ConnectorError, UnknownConnectorError
from app.osint.models import FailureReason
from app.osint.registry import ConnectorRegistry, all_connectors
from tests.osint_fakes import (
    FakeWeb,
    codeberg_url,
    github_url,
    github_user,
    gitlab_url,
    gitlab_user,
    json_response,
    reddit_url,
    reddit_user,
)


def discover(connector, web: FakeWeb, username: str, resolver=None):
    async def go():
        async with web.client() as client:
            fetcher = web.fetcher(client) if resolver is None else web.fetcher(client, resolver)
            return await connector.discover_username(username, fetcher)

    return asyncio.run(go())


def failure(connector, web: FakeWeb, username: str, **kwargs) -> FailureReason:
    with pytest.raises(ConnectorError) as exc_info:
        discover(connector, web, username, **kwargs)
    return exc_info.value.reason


CONNECTOR_URLS = [
    (GitHubConnector(), github_url),
    (GitLabConnector(), gitlab_url),
    (RedditConnector(), reddit_url),
]

COMMON_FAILURES = [
    (httpx.Response(429), FailureReason.RATE_LIMITED),
    (httpx.Response(403), FailureReason.ACCESS_DENIED),
    (httpx.Response(500), FailureReason.SERVER_ERROR),
    (httpx.Response(503), FailureReason.SERVER_ERROR),
    (httpx.Response(418), FailureReason.UNEXPECTED_STATUS),
    (httpx.ReadTimeout("slow"), FailureReason.TIMEOUT),
    (httpx.ConnectError("down"), FailureReason.NETWORK_ERROR),
    (httpx.Response(200, content=b"<html>not json</html>"), FailureReason.INVALID_RESPONSE),
]


@pytest.mark.parametrize(("connector", "url"), CONNECTOR_URLS, ids=["github", "gitlab", "reddit"])
@pytest.mark.parametrize(("reply", "reason"), COMMON_FAILURES, ids=[r.name for _, r in COMMON_FAILURES])
def test_api_connector_failures(connector, url, reply, reason: FailureReason) -> None:
    assert failure(connector, FakeWeb().route(url("john_doe"), reply), "john_doe") is reason


# --- GitHub -----------------------------------------------------------------------------------------


def test_github_found_with_public_fields() -> None:
    web = FakeWeb().route(
        github_url("john_doe"),
        github_user(
            "John_Doe",
            name="John Doe",
            bio="Builds things",
            avatar_url="https://avatars.githubusercontent.com/u/1",
            blog="https://johndoe.dev",
            location="Chennai",
            public_repos=12,
            followers=3,
            email="should-not-be-kept@example.com",
        ),
    )
    [candidate] = discover(GitHubConnector(), web, "john_doe")
    assert candidate.username == "John_Doe"
    assert candidate.profile_url == "https://github.com/John_Doe"
    assert (candidate.display_name, candidate.bio, candidate.location) == ("John Doe", "Builds things", "Chennai")
    assert candidate.website_url == "https://johndoe.dev"
    assert candidate.public_metadata == {"public_repos": 12, "followers": 3}
    assert "email" not in candidate.public_metadata
    assert candidate.discovery_method == "github_users_api"


def test_github_missing_fields_stay_none() -> None:
    [candidate] = discover(GitHubConnector(), FakeWeb().route(github_url("x1"), github_user("x1", name="", bio=None, blog="javascript:alert(1)")), "x1")
    assert (candidate.display_name, candidate.bio, candidate.location, candidate.website_url) == (None, None, None, None)


def test_github_not_found() -> None:
    assert discover(GitHubConnector(), FakeWeb().route(github_url("ghost"), httpx.Response(404)), "ghost") == []


def test_github_403_with_exhausted_quota_is_rate_limited() -> None:
    reply = httpx.Response(403, headers={"x-ratelimit-remaining": "0"})
    assert failure(GitHubConnector(), FakeWeb().route(github_url("x"), reply), "x") is FailureReason.RATE_LIMITED


def test_github_response_without_login_is_invalid() -> None:
    web = FakeWeb().route(github_url("x"), json_response(200, {"message": "odd"}))
    assert failure(GitHubConnector(), web, "x") is FailureReason.INVALID_RESPONSE


# --- GitLab -----------------------------------------------------------------------------------------


def test_gitlab_found() -> None:
    web = FakeWeb().route(gitlab_url("john_doe"), gitlab_user("john_doe", name="John", state="active", avatar_url="https://gitlab.com/a.png"))
    [candidate] = discover(GitLabConnector(), web, "john_doe")
    assert (candidate.profile_url, candidate.display_name) == ("https://gitlab.com/john_doe", "John")
    assert candidate.public_metadata == {"state": "active"}
    assert candidate.bio is None  # not returned by this endpoint, so not invented


def test_gitlab_empty_list_is_not_found() -> None:
    assert discover(GitLabConnector(), FakeWeb().route(gitlab_url("ghost"), json_response(200, [])), "ghost") == []


def test_gitlab_ignores_non_matching_usernames() -> None:
    assert discover(GitLabConnector(), FakeWeb().route(gitlab_url("john"), gitlab_user("johnny")), "john") == []


def test_gitlab_non_list_is_invalid() -> None:
    assert failure(GitLabConnector(), FakeWeb().route(gitlab_url("x"), json_response(200, {"a": 1})), "x") is FailureReason.INVALID_RESPONSE


# --- Reddit -----------------------------------------------------------------------------------------


def test_reddit_found() -> None:
    web = FakeWeb().route(
        reddit_url("john_doe"),
        reddit_user(
            "John_Doe",
            total_karma=42,
            icon_img="https://styles.redditmedia.com/i.png?a=1&amp;b=2",
            subreddit={"title": "John", "public_description": "hi"},
        ),
    )
    [candidate] = discover(RedditConnector(), web, "john_doe")
    assert candidate.profile_url == "https://www.reddit.com/user/John_Doe"
    assert (candidate.display_name, candidate.bio) == ("John", "hi")
    assert candidate.avatar_url == "https://styles.redditmedia.com/i.png?a=1&b=2"
    assert candidate.public_metadata == {"total_karma": 42}


def test_reddit_not_found() -> None:
    assert discover(RedditConnector(), FakeWeb().route(reddit_url("ghost"), httpx.Response(404)), "ghost") == []


def test_reddit_non_user_payload_is_invalid() -> None:
    web = FakeWeb().route(reddit_url("x"), json_response(200, {"kind": "t5", "data": {"name": "x"}}))
    assert failure(RedditConnector(), web, "x") is FailureReason.INVALID_RESPONSE


# --- Generic ----------------------------------------------------------------------------------------

CODEBERG = GenericSiteConnector(GenericSiteConfig(key="codeberg", platform="Codeberg", profile_url_template="https://codeberg.org/{username}"))


def test_generic_found_uses_configured_url_only() -> None:
    web = FakeWeb().route(codeberg_url("john_doe"), httpx.Response(200, content=b"<html>huge page</html>"))
    [candidate] = discover(CODEBERG, web, "john_doe")
    assert (candidate.profile_url, candidate.discovery_method) == ("https://codeberg.org/john_doe", "http_status")
    assert candidate.display_name is None  # nothing is parsed from the page
    assert [str(r.url) for r in web.requests] == ["https://codeberg.org/john_doe"]


def test_generic_not_found_and_failures() -> None:
    assert discover(CODEBERG, FakeWeb().route(codeberg_url("ghost"), httpx.Response(404)), "ghost") == []
    assert failure(CODEBERG, FakeWeb().route(codeberg_url("x"), httpx.Response(500)), "x") is FailureReason.SERVER_ERROR
    assert failure(CODEBERG, FakeWeb().route(codeberg_url("x"), httpx.Response(429)), "x") is FailureReason.RATE_LIMITED


def test_generic_private_destination_blocked() -> None:
    async def private(host: str) -> list[str]:
        return ["10.1.2.3"]

    web = FakeWeb().route(codeberg_url("x"), httpx.Response(200))
    assert failure(CODEBERG, web, "x", resolver=private) is FailureReason.BLOCKED_DESTINATION
    assert web.requests == []


@pytest.mark.parametrize(
    "template",
    ["http://example.org/{username}", "file:///{username}", "ftp://example.org/{username}", "https://example.org/profile", "not a url"],
)
def test_generic_site_config_rejects_unsafe_templates(template: str) -> None:
    with pytest.raises(ValueError):
        GenericSiteConfig(key="bad", platform="Bad", profile_url_template=template)


def test_generic_only_allows_its_own_host() -> None:
    assert CODEBERG.allowed_hosts == frozenset({"codeberg.org"})


@pytest.mark.parametrize("username", [".", "..", "-", "._-"])
def test_generic_refuses_usernames_that_would_alter_the_path(username: str) -> None:
    web = FakeWeb()
    assert failure(CODEBERG, web, username) is FailureReason.UNSUPPORTED_USERNAME
    assert web.requests == []


# --- Registry ---------------------------------------------------------------------------------------


def test_registry_loads_all_connectors() -> None:
    registry = ConnectorRegistry(all_connectors())
    assert [c.key for c in registry.enabled()] == [
        "github",
        "linkedin",
        "instagram",
        "facebook",
        "x",
        "gitlab",
        "reddit",
        "codeberg",
        "devto",
        "keybase",
    ]


def test_registry_enables_only_configured_connectors() -> None:
    registry = ConnectorRegistry(all_connectors(), enabled=["gitlab", "github"])
    assert [c.key for c in registry.enabled()] == ["github", "gitlab"]
    assert registry.get("reddit").platform == "Reddit"  # known but disabled


def test_registry_rejects_unknown_connectors() -> None:
    with pytest.raises(UnknownConnectorError):
        ConnectorRegistry(all_connectors(), enabled=["github", "myspace"])
    with pytest.raises(UnknownConnectorError):
        ConnectorRegistry(all_connectors()).get("myspace")


def test_registry_rejects_duplicate_keys() -> None:
    with pytest.raises(ValueError):
        ConnectorRegistry([GitHubConnector(), GitHubConnector()])


def test_default_settings_do_not_enable_reddit() -> None:
    from app.core.config import Settings

    assert "reddit" not in Settings().osint_enabled_connectors
    ConnectorRegistry(all_connectors(), enabled=Settings().osint_enabled_connectors)  # all keys valid
