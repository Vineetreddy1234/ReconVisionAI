from collections.abc import Iterable
from functools import cache

from app.osint.base import Connector
from app.osint.connectors.generic import GENERIC_SITES, GenericSiteConnector
from app.osint.connectors.github import GitHubConnector
from app.osint.connectors.gitlab import GitLabConnector
from app.osint.connectors.linkedin import LinkedInConnector
from app.osint.connectors.reddit import RedditConnector
from app.osint.connectors.social import FacebookConnector, InstagramConnector, XConnector
from app.osint.exceptions import UnknownConnectorError


def all_connectors() -> list[Connector]:
    """Every connector the application knows. Add new connectors here; the engine needs no changes."""
    return [
        GitHubConnector(),
        LinkedInConnector(),
        InstagramConnector(),
        FacebookConnector(),
        XConnector(),
        GitLabConnector(),
        RedditConnector(),
        *(GenericSiteConnector(site) for site in GENERIC_SITES),
    ]


class ConnectorRegistry:
    def __init__(self, connectors: Iterable[Connector], enabled: Iterable[str] | None = None) -> None:
        self._connectors: dict[str, Connector] = {}
        for connector in connectors:
            if connector.key in self._connectors:
                raise ValueError(f"duplicate connector key {connector.key!r}")
            self._connectors[connector.key] = connector
        enabled_keys = list(self._connectors) if enabled is None else list(enabled)
        for key in enabled_keys:
            self.get(key)  # unknown keys are a configuration error, not silently ignored
        self._enabled = [key for key in self._connectors if key in set(enabled_keys)]

    def get(self, key: str) -> Connector:
        try:
            return self._connectors[key]
        except KeyError:
            raise UnknownConnectorError(f"unknown OSINT connector {key!r}") from None

    def enabled(self) -> list[Connector]:
        return [self._connectors[key] for key in self._enabled]


@cache
def _known_platforms() -> dict[str, str]:
    return {connector.key: connector.platform for connector in all_connectors()}


def known_platform(key: str) -> str:
    """Display name for any known connector key (enabled or not); unknown keys are shown as-is."""
    return _known_platforms().get(key, key)
