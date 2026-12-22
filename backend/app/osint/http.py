"""The only way connectors reach the network.

Every request is checked against SSRF rules before it is sent, and again for each redirect hop:
- HTTPS only, default port, no credentials in the URL;
- the host must be on the calling connector's allowlist (connectors never fetch user-supplied URLs)
  and must not look internal (localhost, dotless names, .local/.internal/...);
- every address the host resolves to must be a public (globally routable) IP, so loopback, private,
  link-local and other reserved ranges are refused even for allowlisted names.

Responses are size-capped and time-limited, redirects are followed manually (and re-checked), and no
cookies or credentials are sent. Ceiling: the address check and the connection resolve DNS separately,
so a hostile DNS server could still race them (rebinding); the fixed host allowlist limits this to the
connector's own domains.
"""

import asyncio
import ipaddress
import json
import socket
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx2 as httpx

from app.osint.exceptions import ConnectorError
from app.osint.models import FailureReason

USER_AGENT = "ReconVisionAI/0.1 (educational OSINT project; public profiles only)"
MAX_RESPONSE_BYTES = 512 * 1024
MAX_REDIRECTS = 3
INTERNAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")

Resolver = Callable[[str], Awaitable[list[str]]]


async def resolve_host(host: str) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


@dataclass(frozen=True)
class FetchResponse:
    status_code: int
    headers: httpx.Headers
    body: bytes
    url: str

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "response is not valid JSON") from None


class SafeFetcher:
    def __init__(self, client: httpx.AsyncClient, resolver: Resolver = resolve_host) -> None:
        self._client = client
        self._resolver = resolver

    async def check_destination(self, url: str, allowed_hosts: Collection[str]) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https":
            raise ConnectorError(FailureReason.BLOCKED_DESTINATION, "only https is allowed")
        host = (parts.hostname or "").lower()
        if not host or parts.username or parts.password or parts.port not in (None, 443):
            raise ConnectorError(FailureReason.BLOCKED_DESTINATION, "malformed or non-default destination")
        if host not in allowed_hosts:
            raise ConnectorError(FailureReason.BLOCKED_DESTINATION, f"host {host} is not allowlisted")
        if "." not in host or host.endswith(INTERNAL_SUFFIXES) or host == "localhost":
            raise ConnectorError(FailureReason.BLOCKED_DESTINATION, "internal hostnames are not allowed")
        try:
            ipaddress.ip_address(host)
            raise ConnectorError(FailureReason.BLOCKED_DESTINATION, "IP-literal hosts are not allowed")
        except ValueError:
            pass  # a hostname, as expected
        try:
            addresses = await self._resolver(host)
        except OSError:
            raise ConnectorError(FailureReason.NETWORK_ERROR, "DNS resolution failed") from None
        if not addresses or not all(ipaddress.ip_address(address).is_global for address in addresses):
            raise ConnectorError(FailureReason.BLOCKED_DESTINATION, f"{host} resolves to a non-public address")

    async def get(
        self,
        url: str,
        allowed_hosts: Collection[str],
        headers: dict[str, str] | None = None,
        read_body: bool = True,
    ) -> FetchResponse:
        """GET with SSRF checks on every hop. read_body=False stops after the status line and headers."""
        for _ in range(MAX_REDIRECTS + 1):
            await self.check_destination(url, allowed_hosts)
            response = await self._get_once(url, headers or {}, read_body)
            if response.status_code in (301, 302, 303, 307, 308) and "location" in response.headers:
                url = urljoin(url, response.headers["location"])
                continue
            return response
        raise ConnectorError(FailureReason.UNEXPECTED_STATUS, "too many redirects")

    async def _get_once(self, url: str, headers: dict[str, str], read_body: bool) -> FetchResponse:
        request_headers = {"User-Agent": USER_AGENT, **headers}
        try:
            async with self._client.stream("GET", url, headers=request_headers, follow_redirects=False) as response:
                if not read_body:
                    return FetchResponse(response.status_code, response.headers, b"", url)
                declared = response.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
                    raise ConnectorError(FailureReason.RESPONSE_TOO_LARGE)
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise ConnectorError(FailureReason.RESPONSE_TOO_LARGE)
                return FetchResponse(response.status_code, response.headers, bytes(body), url)
        except httpx.TimeoutException:
            raise ConnectorError(FailureReason.TIMEOUT) from None
        except httpx.HTTPError:
            raise ConnectorError(FailureReason.NETWORK_ERROR) from None


def new_http_client(timeout_seconds: float, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    # No cookie persistence across requests matters here: a fresh client is created per discovery run.
    return httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds), transport=transport, trust_env=False)


def raise_for_failure_status(response: FetchResponse) -> None:
    """Map non-success statuses (other than a connector's own 'not found' handling) to failures."""
    status = response.status_code
    if status == 429:
        raise ConnectorError(FailureReason.RATE_LIMITED)
    if status in (401, 403):
        raise ConnectorError(FailureReason.ACCESS_DENIED)
    if status >= 500:
        raise ConnectorError(FailureReason.SERVER_ERROR)
    if status != 200:
        raise ConnectorError(FailureReason.UNEXPECTED_STATUS, f"HTTP {status}")
