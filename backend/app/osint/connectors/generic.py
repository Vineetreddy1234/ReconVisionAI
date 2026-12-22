"""Generic connector for sites without an API: an explicitly configured profile URL template whose HTTP
status says whether the profile exists. It fetches exactly one allowlisted URL per username, never a
user-supplied URL, never follows links, and parses nothing from the page."""

from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from app.models import SourceType
from app.osint.base import Connector
from app.osint.exceptions import ConnectorError
from app.osint.http import SafeFetcher, raise_for_failure_status
from app.osint.models import FailureReason, ProfileCandidate


@dataclass(frozen=True)
class GenericSiteConfig:
    key: str
    platform: str
    profile_url_template: str  # must contain "{username}"; host becomes the only allowed host
    not_found_statuses: frozenset[int] = frozenset({404})
    case_insensitive_paths: bool = True

    def __post_init__(self) -> None:
        parts = urlsplit(self.profile_url_template.replace("{username}", "x"))
        if parts.scheme != "https" or not parts.hostname or "{username}" not in self.profile_url_template:
            raise ValueError(f"invalid generic site template for {self.key!r}")


class GenericSiteConnector(Connector):
    source_name = "Generic Website"
    source_type = SourceType.WEBSITE
    discovery_mode = "public_http"

    def __init__(self, config: GenericSiteConfig) -> None:
        self.config = config
        # Per-instance values for the class-level contract attributes.
        self.key = config.key
        self.platform = config.platform
        self.case_insensitive_paths = config.case_insensitive_paths
        self.allowed_hosts = frozenset({urlsplit(config.profile_url_template).hostname or ""})

    async def discover_username(self, username: str, fetcher: SafeFetcher) -> list[ProfileCandidate]:
        if not any(char.isalnum() for char in username):
            # e.g. "." or "..": would turn into a path segment that changes the URL's meaning.
            raise ConnectorError(FailureReason.UNSUPPORTED_USERNAME)
        url = self.config.profile_url_template.replace("{username}", quote(username, safe=""))
        response = await fetcher.get(url, self.allowed_hosts, read_body=False)  # the status is the answer
        if response.status_code in self.config.not_found_statuses:
            return []
        raise_for_failure_status(response)
        return [ProfileCandidate(username=username, profile_url=url, discovery_method="http_status")]


# Sites configured for the generic connector, each verified to return a real 404 for unknown users and
# to allow these profile paths in robots.txt (checked 2026-10). Sites that answer unknown users with
# 200 (soft 404s or bot challenges, e.g. PyPI) must not be added: they would report false matches.
GENERIC_SITES: tuple[GenericSiteConfig, ...] = (
    GenericSiteConfig(key="codeberg", platform="Codeberg", profile_url_template="https://codeberg.org/{username}"),
    GenericSiteConfig(key="devto", platform="DEV Community", profile_url_template="https://dev.to/{username}"),
    GenericSiteConfig(key="keybase", platform="Keybase", profile_url_template="https://keybase.io/{username}"),
)
