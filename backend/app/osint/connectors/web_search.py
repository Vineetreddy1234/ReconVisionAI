"""Profiles found through web search (SerpApi's Google results restricted to one site), never by contacting
the site itself. Used for platforms that offer no public profile lookup and forbid automated access
(LinkedIn): only what a search engine has already indexed is found, and only profile pages are
kept (company pages and other links are ignored). Needs SERPAPI_API_KEY.
"""

import math
import re
from abc import abstractmethod
from urllib.parse import urlencode, urlsplit

from app.core.config import get_settings
from app.osint.base import Connector, text_or_none
from app.osint.exceptions import ConnectorError
from app.osint.http import SafeFetcher, raise_for_failure_status
from app.osint.models import FailureReason, ProfileCandidate

SERPAPI = "serpapi.com"
# Search result thumbnails are served by SerpApi or Google's image cache; nothing else is fetched.
THUMBNAIL_HOSTS = frozenset({SERPAPI, *(f"encrypted-tbn{i}.gstatic.com" for i in range(4))})
RESULTS_PER_PAGE = 10  # Google serves 10 results per search page
SETUP_HINT = "Add SERPAPI_API_KEY to backend/.env (free plan at serpapi.com) and restart the backend."


class WebSearchConnector(Connector):
    """One search-engine-backed platform. Subclasses say which site to search and how to read a result."""

    allowed_hosts = THUMBNAIL_HOSTS
    discovery_mode = "indexed_search"
    setup_hint = SETUP_HINT
    site: str  # as_sitesearch value, e.g. "linkedin.com/in"
    exact_method: str  # discovery_method when the profile's handle is the searched username
    similar_method: str

    def is_configured(self) -> bool:
        return bool(get_settings().serpapi_api_key.strip())

    @abstractmethod
    def result_limit(self) -> int: ...

    @abstractmethod
    def parse(self, result: dict, username: str) -> ProfileCandidate | None:
        """A profile candidate for a search result that is a profile page, else None (posts and the like)."""

    def query(self, username: str) -> str:
        """The username as typed, or as a name ("daman-reddy" -> "daman reddy"): profile pages show names."""
        return name_or_username(username)

    async def discover_username(self, username: str, fetcher: SafeFetcher) -> list[ProfileCandidate]:
        api_key = get_settings().serpapi_api_key.strip()
        if not api_key:
            raise ConnectorError(FailureReason.ACCESS_DENIED, "SERPAPI_API_KEY is not set")
        limit = max(1, min(self.result_limit(), 20))

        found: list[ProfileCandidate] = []
        seen: set[str] = set()
        # Google returns at most 10 results per search (it ignores `num` since 2025), and each page is one
        # SerpApi search: one page for up to 10 results, two for up to 20.
        for page in range(math.ceil(limit / RESULTS_PER_PAGE)):
            try:
                results = await self._search_page(username, page, api_key, fetcher)
            except ConnectorError:
                if page == 0:
                    raise
                break  # a later page failed (e.g. the quota ran out): keep what the first page found
            for result in results:
                candidate = self.parse(result, username) if isinstance(result, dict) else None
                if candidate is None or candidate.profile_url in seen or len(found) == limit:
                    continue
                if not self._related(candidate, username):
                    continue  # search engines pad results with unrelated people
                seen.add(candidate.profile_url)
                found.append(await with_thumbnail(candidate, result, fetcher))
            if len(results) < RESULTS_PER_PAGE or len(found) == limit:
                break
        # The exact username first, like GitHub.
        return sorted(found, key=lambda c: c.discovery_method != self.exact_method)

    async def _search_page(self, username: str, page: int, api_key: str, fetcher: SafeFetcher) -> list:
        # Restricted with `as_sitesearch` rather than a `site:` operator in the query: Google sometimes drops
        # the operator and returns other sites, but honours the parameter.
        params: dict[str, object] = {"engine": "google", "q": self.query(username), "as_sitesearch": self.site}
        if page:
            params["start"] = page * RESULTS_PER_PAGE
        params["api_key"] = api_key
        response = await fetcher.get(f"https://{SERPAPI}/search.json?{urlencode(params)}", {SERPAPI})
        if response.status_code in (401, 403):
            raise ConnectorError(FailureReason.ACCESS_DENIED, "SerpApi rejected the API key")
        if response.status_code == 429:
            raise ConnectorError(FailureReason.RATE_LIMITED)
        raise_for_failure_status(response)

        data = response.json()
        if not isinstance(data, dict):
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "not an object")
        error = text_or_none(data.get("error"), 300)
        if error:
            if "hasn't returned any results" in error:
                return []  # a search with no results is a valid "not found"
            if "run out of searches" in error or "limit" in error.lower():
                raise ConnectorError(FailureReason.RATE_LIMITED)
            raise ConnectorError(FailureReason.ACCESS_DENIED, "SerpApi returned an error")
        results = data.get("organic_results")
        return results if isinstance(results, list) else []

    def _related(self, candidate: ProfileCandidate, username: str) -> bool:
        """Like GitHub's "similar" (a login containing the username): every word of the searched username must
        appear in the profile's handle or its display name. The exact match always counts."""
        if candidate.discovery_method == self.exact_method:
            return True
        compact = re.sub(r"[._\s-]+", "", username.lower())
        words = [w for w in re.split(r"[._\s-]+", username.lower()) if w]
        haystacks = (
            candidate.username.lower(),
            re.sub(r"[._\s-]+", "", candidate.username.lower()),
            (candidate.display_name or "").lower(),
            re.sub(r"[._\s-]+", "", (candidate.display_name or "").lower()),
        )
        return any((compact and compact in text) or (words and all(word in text for word in words)) for text in haystacks)


def name_or_username(username: str) -> str:
    name = re.sub(r"[._-]+", " ", username).strip()
    return f'"{name}" OR "{username}"' if name and name != username else f'"{username}"'


async def with_thumbnail(candidate: ProfileCandidate, result: dict, fetcher: SafeFetcher) -> ProfileCandidate:
    """Attach the search result's thumbnail (for photo matching) when the search engine provides one.
    Unlike other connectors this URL comes from the response, so only the image hosts above are allowed."""
    thumbnail = result.get("thumbnail")
    if not isinstance(thumbnail, str) or urlsplit(thumbnail).scheme != "https" or urlsplit(thumbnail).hostname not in THUMBNAIL_HOSTS:
        return candidate
    try:
        response = await fetcher.get(thumbnail, THUMBNAIL_HOSTS)
    except ConnectorError:
        return candidate
    if response.status_code != 200 or not response.body:
        return candidate
    return ProfileCandidate(**{**candidate.__dict__, "photo": response.body, "avatar_url": thumbnail})
