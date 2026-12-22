"""SSRF and transport-safety rules of the single outbound HTTP path (app/osint/http.py)."""

import asyncio

import httpx2 as httpx
import pytest

from app.osint.exceptions import ConnectorError
from app.osint.http import MAX_RESPONSE_BYTES, SafeFetcher
from app.osint.models import FailureReason
from tests.osint_fakes import FakeWeb, public_resolver

HOSTS = {"api.example.org"}
OK_URL = "https://api.example.org/users/x"


def fetch(web: FakeWeb, url: str, resolver=public_resolver, hosts=HOSTS, **kwargs):
    async def go():
        async with web.client() as client:
            return await SafeFetcher(client, resolver).get(url, hosts, **kwargs)

    return asyncio.run(go())


def reason_of(web: FakeWeb, url: str, **kwargs) -> FailureReason:
    with pytest.raises(ConnectorError) as exc_info:
        fetch(web, url, **kwargs)
    return exc_info.value.reason


def resolving_to(*addresses: str):
    async def resolver(host: str) -> list[str]:
        return list(addresses)

    return resolver


def test_allowed_public_https_request_succeeds() -> None:
    web = FakeWeb().route(OK_URL, httpx.Response(200, content=b"{}"))
    response = fetch(web, OK_URL)
    assert response.status_code == 200
    assert web.requests[0].headers["user-agent"].startswith("ReconVisionAI/")
    assert "cookie" not in web.requests[0].headers and "authorization" not in web.requests[0].headers


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.org/users/x",  # not https
        "file:///etc/passwd",
        "ftp://api.example.org/x",
        "https://evil.example.com/users/x",  # not allowlisted
        "https://localhost/x",
        "https://intranet/x",  # dotless internal name
        "https://printer.local/x",
        "https://metadata.google.internal/x",
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://user:pass@api.example.org/x",  # credentials in URL
        "https://api.example.org:8443/x",  # non-default port
        "https:///nohost",
    ],
)
def test_disallowed_destinations_are_blocked_before_any_request(url: str) -> None:
    web = FakeWeb()
    assert reason_of(web, url, hosts=HOSTS | {"localhost", "127.0.0.1", "::1", "intranet", "printer.local", "metadata.google.internal"}) is FailureReason.BLOCKED_DESTINATION
    assert web.requests == []


@pytest.mark.parametrize(
    "addresses",
    [
        ("127.0.0.1",),
        ("10.0.0.5",),
        ("172.16.3.4",),
        ("192.168.1.10",),
        ("169.254.169.254",),  # cloud metadata endpoint
        ("::1",),
        ("fc00::1",),
        ("fe80::1",),
        ("0.0.0.0",),
        ("140.82.112.5", "192.168.1.10"),  # one private answer is enough to refuse
    ],
)
def test_allowlisted_host_resolving_to_non_public_address_is_blocked(addresses: tuple[str, ...]) -> None:
    web = FakeWeb().route(OK_URL, httpx.Response(200))
    assert reason_of(web, OK_URL, resolver=resolving_to(*addresses)) is FailureReason.BLOCKED_DESTINATION
    assert web.requests == []


def test_dns_failure_is_a_network_error() -> None:
    async def failing(host: str) -> list[str]:
        raise OSError("no such host")

    assert reason_of(FakeWeb(), OK_URL, resolver=failing) is FailureReason.NETWORK_ERROR


def test_redirects_are_rechecked_and_offsite_redirects_blocked() -> None:
    web = FakeWeb().route(OK_URL, httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"}))
    assert reason_of(web, OK_URL) is FailureReason.BLOCKED_DESTINATION
    assert len(web.requests) == 1  # the redirect target was never requested


def test_same_host_redirect_is_followed() -> None:
    web = (
        FakeWeb()
        .route(OK_URL, httpx.Response(301, headers={"location": "/users/x/"}))
        .route("https://api.example.org/users/x/", httpx.Response(200, content=b"ok"))
    )
    response = fetch(web, OK_URL)
    assert (response.status_code, response.body) == (200, b"ok")


def test_redirect_loops_are_bounded() -> None:
    web = FakeWeb().route(OK_URL, httpx.Response(302, headers={"location": OK_URL}))
    assert reason_of(web, OK_URL) is FailureReason.UNEXPECTED_STATUS
    assert len(web.requests) == 4


def test_oversized_responses_are_refused() -> None:
    big = b"x" * (MAX_RESPONSE_BYTES + 1)
    assert reason_of(FakeWeb().route(OK_URL, httpx.Response(200, content=big)), OK_URL) is FailureReason.RESPONSE_TOO_LARGE


def test_status_only_fetch_does_not_read_body() -> None:
    big = b"x" * (MAX_RESPONSE_BYTES * 2)
    response = fetch(FakeWeb().route(OK_URL, httpx.Response(200, content=big)), OK_URL, read_body=False)
    assert (response.status_code, response.body) == (200, b"")


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (httpx.ConnectTimeout("slow"), FailureReason.TIMEOUT),
        (httpx.ReadTimeout("slow"), FailureReason.TIMEOUT),
        (httpx.ConnectError("refused"), FailureReason.NETWORK_ERROR),
    ],
)
def test_transport_errors_map_to_reasons(error: Exception, reason: FailureReason) -> None:
    assert reason_of(FakeWeb().route(OK_URL, error), OK_URL) is reason


def test_invalid_json_is_an_invalid_response() -> None:
    response = fetch(FakeWeb().route(OK_URL, httpx.Response(200, content=b"<html>")), OK_URL)
    with pytest.raises(ConnectorError) as exc_info:
        response.json()
    assert exc_info.value.reason is FailureReason.INVALID_RESPONSE
