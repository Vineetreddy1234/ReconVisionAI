"""Runs connectors against usernames with isolation and bounded concurrency. Network only: no database."""

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import httpx2 as httpx

from app.core.config import get_settings
from app.osint.base import Connector
from app.osint.exceptions import ConnectorError
from app.osint.http import Resolver, SafeFetcher, new_http_client, resolve_host
from app.osint.models import CheckOutcome, CheckResult, FailureReason
from app.osint.registry import ConnectorRegistry, all_connectors


@dataclass(frozen=True)
class UsernameTarget:
    input_id: int
    username: str


class OsintEngine:
    def __init__(
        self,
        registry: ConnectorRegistry,
        client_factory: Callable[[], httpx.AsyncClient],
        resolver: Resolver = resolve_host,
        max_concurrency: int = 4,
    ) -> None:
        self.registry = registry
        self._client_factory = client_factory
        self._resolver = resolver
        self._max_concurrency = max_concurrency

    def run(self, targets: Sequence[UsernameTarget], connectors: Sequence[Connector]) -> list[CheckResult]:
        """Check every username against every connector. Never raises for a single check's failure."""
        return asyncio.run(self._run(targets, connectors))

    async def _run(self, targets: Sequence[UsernameTarget], connectors: Sequence[Connector]) -> list[CheckResult]:
        overall = asyncio.Semaphore(self._max_concurrency)
        # One request at a time per source keeps us polite to each site.
        per_source = {connector.key: asyncio.Semaphore(1) for connector in connectors}
        async with self._client_factory() as client:
            fetcher = SafeFetcher(client, self._resolver)

            async def check(target: UsernameTarget, connector: Connector) -> CheckResult:
                async with per_source[connector.key], overall:
                    return await _check_one(fetcher, target, connector)

            return list(await asyncio.gather(*(check(t, c) for t in targets for c in connectors)))


async def _check_one(fetcher: SafeFetcher, target: UsernameTarget, connector: Connector) -> CheckResult:
    started = time.perf_counter()

    def result(outcome: CheckOutcome, candidates=(), reason: FailureReason | None = None) -> CheckResult:
        return CheckResult(
            input_id=target.input_id,
            username=target.username,
            connector=connector.key,
            outcome=outcome,
            duration_ms=round((time.perf_counter() - started) * 1000),
            candidates=tuple(candidates),
            failure_reason=reason,
        )

    try:
        candidates = await connector.discover_username(target.username, fetcher)
    except ConnectorError as exc:
        return result(CheckOutcome.FAILED, reason=exc.reason)
    except Exception:  # a connector bug must not take down the other checks
        return result(CheckOutcome.FAILED, reason=FailureReason.INTERNAL_ERROR)
    return result(CheckOutcome.FOUND if candidates else CheckOutcome.NOT_FOUND, candidates)


def get_osint_engine() -> OsintEngine:
    """FastAPI dependency (overridden in tests with a mocked transport)."""
    settings = get_settings()
    return OsintEngine(
        registry=ConnectorRegistry(all_connectors(), enabled=settings.osint_enabled_connectors),
        client_factory=lambda: new_http_client(settings.osint_request_timeout_seconds),
        max_concurrency=settings.osint_max_concurrency,
    )
