"""Deterministic stand-ins for the internet: a fake web (httpx MockTransport) and fake DNS."""

import json
from collections.abc import Callable, Iterable
from typing import Any

import httpx2 as httpx

from app.osint.engine import OsintEngine
from app.osint.http import SafeFetcher, new_http_client
from app.osint.registry import ConnectorRegistry, all_connectors

PUBLIC_IP = "140.82.112.5"
TEST_CONNECTORS = ["github", "gitlab", "reddit", "codeberg"]

Reply = httpx.Response | Exception | Callable[[httpx.Request], httpx.Response]


async def public_resolver(host: str) -> list[str]:
    return [PUBLIC_IP]


def json_response(status: int, body: Any, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(body).encode(), headers={"content-type": "application/json", **(headers or {})})


class FakeWeb:
    """Exact-URL routes. Unrouted URLs answer 418 and are recorded, so tests notice unexpected calls."""

    def __init__(self) -> None:
        self.routes: dict[str, Reply] = {}
        self.requests: list[httpx.Request] = []
        self.unrouted: list[str] = []

    def route(self, url: str, reply: Reply) -> "FakeWeb":
        self.routes[url] = reply
        return self

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.routes.get(str(request.url))
        if reply is None:
            self.unrouted.append(str(request.url))
            return httpx.Response(418)
        if isinstance(reply, Exception):
            raise reply
        return reply(request) if callable(reply) else reply

    def client(self) -> httpx.AsyncClient:
        return new_http_client(5, transport=httpx.MockTransport(self.handler))

    def fetcher(self, client: httpx.AsyncClient, resolver=public_resolver) -> SafeFetcher:
        return SafeFetcher(client, resolver)

    def engine(self, enabled: Iterable[str] = TEST_CONNECTORS, max_concurrency: int = 4) -> OsintEngine:
        return OsintEngine(
            ConnectorRegistry(all_connectors(), enabled=list(enabled)),
            client_factory=self.client,
            resolver=public_resolver,
            max_concurrency=max_concurrency,
        )


# --- Canned responses per connector -----------------------------------------------------------------


def github_url(username: str) -> str:
    return f"https://api.github.com/users/{username}"


def gitlab_url(username: str) -> str:
    return f"https://gitlab.com/api/v4/users?username={username}"


def reddit_url(username: str) -> str:
    return f"https://www.reddit.com/user/{username}/about.json"


def codeberg_url(username: str) -> str:
    return f"https://codeberg.org/{username}"


def github_user(login: str, **fields: Any) -> httpx.Response:
    return json_response(200, {"login": login, "html_url": f"https://github.com/{login}", **fields})


def gitlab_user(username: str, **fields: Any) -> httpx.Response:
    return json_response(200, [{"id": 7, "username": username, "web_url": f"https://gitlab.com/{username}", **fields}])


def reddit_user(name: str, **fields: Any) -> httpx.Response:
    return json_response(200, {"kind": "t2", "data": {"name": name, **fields}})


NOT_FOUND = httpx.Response(404)


def route_all_not_found(web: FakeWeb, username: str) -> FakeWeb:
    return (
        web.route(github_url(username), NOT_FOUND)
        .route(gitlab_url(username), json_response(200, []))
        .route(reddit_url(username), NOT_FOUND)
        .route(codeberg_url(username), NOT_FOUND)
    )
