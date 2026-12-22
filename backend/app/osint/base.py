from abc import ABC, abstractmethod
from urllib.parse import urlsplit, urlunsplit

from app.models import SourceType
from app.osint.http import SafeFetcher
from app.osint.models import ProfileCandidate


class Connector(ABC):
    """One public source. A connector turns a username into zero or more ProfileCandidates.

    Contract:
    - return [] when the source answers that no such public profile exists;
    - raise ConnectorError(reason) when it cannot get a usable answer;
    - only fetch through `fetcher`, only from `allowed_hosts`, never from URLs found in responses;
    - never write to the database.
    """

    key: str  # stable identifier, stored with results ("github")
    platform: str  # display name ("GitHub")
    source_name: str  # row in `sources` this connector's results belong to
    source_type: SourceType
    allowed_hosts: frozenset[str]
    case_insensitive_paths: bool = True
    discovery_mode: str = "official_api"
    # Shown when a source needs setup (e.g. an API key) before it can be searched.
    setup_hint: str | None = None

    def is_configured(self) -> bool:
        """False when the source needs configuration (e.g. an API key) before it can be searched."""
        return True

    @abstractmethod
    async def discover_username(self, username: str, fetcher: SafeFetcher) -> list[ProfileCandidate]: ...

    def canonical_profile_url(self, url: str) -> str:
        """Stable identity for de-duplication: https, lower-case host, no query/fragment/trailing slash."""
        parts = urlsplit(url)
        path = parts.path.rstrip("/") or "/"
        if self.case_insensitive_paths:
            path = path.lower()
        return urlunsplit(("https", (parts.hostname or "").lower(), path, "", ""))


def text_or_none(value: object, max_length: int = 1000) -> str | None:
    """Keep only non-empty strings (trimmed and bounded); anything else becomes None, never a guess."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value[:max_length] if value else None


def web_url_or_none(value: object) -> str | None:
    text = text_or_none(value, 1000)
    return text if text and urlsplit(text).scheme in ("https", "http") and urlsplit(text).hostname else None
