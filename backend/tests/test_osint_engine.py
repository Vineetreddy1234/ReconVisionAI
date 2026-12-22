import asyncio

import httpx2 as httpx

from app.osint.engine import OsintEngine, UsernameTarget
from app.osint.models import CheckOutcome, FailureReason
from app.osint.registry import ConnectorRegistry, all_connectors
from tests.osint_fakes import FakeWeb, codeberg_url, github_url, github_user, gitlab_url, json_response, public_resolver


def test_each_check_is_isolated() -> None:
    web = (
        FakeWeb()
        .route(github_url("john_doe"), github_user("john_doe"))
        .route(gitlab_url("john_doe"), json_response(200, []))
        .route(codeberg_url("john_doe"), httpx.ReadTimeout("slow"))
    )
    results = web.engine(["github", "gitlab", "codeberg"]).run([UsernameTarget(1, "john_doe")], web.engine(["github", "gitlab", "codeberg"]).registry.enabled())
    by_connector = {r.connector: r for r in results}
    assert by_connector["github"].outcome is CheckOutcome.FOUND
    assert by_connector["gitlab"].outcome is CheckOutcome.NOT_FOUND
    assert (by_connector["codeberg"].outcome, by_connector["codeberg"].failure_reason) == (CheckOutcome.FAILED, FailureReason.TIMEOUT)


def test_unexpected_connector_bug_is_contained() -> None:
    class Broken:
        key, platform, allowed_hosts = "broken", "Broken", frozenset()

        async def discover_username(self, username, fetcher):
            raise KeyError("bug")

    web = FakeWeb().route(github_url("x"), github_user("x"))
    engine = web.engine(["github"])
    results = engine.run([UsernameTarget(1, "x")], [Broken(), *engine.registry.enabled()])  # type: ignore[list-item]
    assert {(r.connector, r.outcome, r.failure_reason) for r in results} == {
        ("broken", CheckOutcome.FAILED, FailureReason.INTERNAL_ERROR),
        ("github", CheckOutcome.FOUND, None),
    }


def test_concurrency_is_bounded_and_one_request_per_source_at_a_time() -> None:
    active: dict[str, int] = {"total": 0, "max_total": 0}
    per_host: dict[str, int] = {}
    max_per_host: dict[str, int] = {}

    async def slow_handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        active["total"] += 1
        per_host[host] = per_host.get(host, 0) + 1
        active["max_total"] = max(active["max_total"], active["total"])
        max_per_host[host] = max(max_per_host.get(host, 0), per_host[host])
        await asyncio.sleep(0.01)
        active["total"] -= 1
        per_host[host] -= 1
        return httpx.Response(404)

    engine = OsintEngine(
        ConnectorRegistry(all_connectors(), enabled=["github", "codeberg", "devto", "keybase"]),
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(slow_handler)),
        resolver=public_resolver,
        max_concurrency=3,
    )
    targets = [UsernameTarget(i, f"user{i}") for i in range(5)]
    results = engine.run(targets, engine.registry.enabled())
    assert len(results) == 20
    assert active["max_total"] <= 3
    assert max(max_per_host.values()) == 1
