from urllib.parse import quote

from app.core.config import get_settings
from app.models import SourceType
from app.osint.base import Connector, text_or_none, web_url_or_none
from app.osint.exceptions import ConnectorError
from app.osint.http import FetchResponse, SafeFetcher, raise_for_failure_status
from app.osint.models import FailureReason, ProfileCandidate

API = "api.github.com"
AVATARS = "avatars.githubusercontent.com"
EXACT = "github_users_api"  # the account whose login is exactly the searched username
SIMILAR = "github_user_search"  # another account whose login contains the searched username
PHOTO_SIZE = 256  # pixels; plenty for face detection, a few tens of KB


class GitHubConnector(Connector):
    """Public REST API: the exact account (users API) plus similar logins (user search), each with its
    profile photo for face matching. Unauthenticated GitHub allows ~60 lookups/hour and 10 searches/minute
    per IP; set GITHUB_TOKEN for 5,000/hour."""

    key = "github"
    platform = "GitHub"
    source_name = "GitHub"
    source_type = SourceType.CODE_HOSTING
    allowed_hosts = frozenset({API, AVATARS})

    async def discover_username(self, username: str, fetcher: SafeFetcher) -> list[ProfileCandidate]:
        exact = await self._exact(username, fetcher)
        try:
            # At most GITHUB_SIMILAR_LIMIT accounts in total: the exact one counts towards it.
            room = max(0, get_settings().github_similar_limit - (1 if exact else 0))
            similar = await self._similar(username, fetcher, room, skip=exact.username if exact else None)
        except ConnectorError:
            if exact is None:
                raise
            similar = []  # e.g. the search quota ran out: the exact account is still a valid answer
        candidates = ([exact] if exact else []) + similar
        return [await self._with_photo(candidate, fetcher) for candidate in candidates]

    async def _api(self, url: str, fetcher: SafeFetcher) -> FetchResponse:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        token = get_settings().github_token.strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = await fetcher.get(url, {API}, headers=headers)
        if response.status_code == 401 and token:
            # Expired or revoked local token: fall back to unauthenticated public API instead of failing.
            headers.pop("Authorization", None)
            response = await fetcher.get(url, {API}, headers=headers)
        if response.status_code in (403, 429) and response.headers.get("x-ratelimit-remaining") == "0":
            raise ConnectorError(FailureReason.RATE_LIMITED)
        return response

    async def _exact(self, username: str, fetcher: SafeFetcher) -> ProfileCandidate | None:
        response = await self._api(f"https://{API}/users/{quote(username, safe='')}", fetcher)
        if response.status_code == 404:
            return None
        raise_for_failure_status(response)
        data = response.json()
        if not isinstance(data, dict):
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "not an object")
        candidate = _candidate(data, EXACT)
        if candidate is None:
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "missing login")
        return candidate

    async def _similar(self, username: str, fetcher: SafeFetcher, limit: int, skip: str | None) -> list[ProfileCandidate]:
        if limit == 0:
            return []
        # Usernames are validated to [A-Za-z0-9._-], so they cannot inject other search qualifiers.
        query = quote(f"{username} in:login", safe="")
        response = await self._api(f"https://{API}/search/users?q={query}&per_page={min(limit + 1, 100)}", fetcher)
        raise_for_failure_status(response)
        data = response.json()
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "missing items")
        found: list[ProfileCandidate] = []
        for item in items:
            candidate = _candidate(item, SIMILAR) if isinstance(item, dict) else None
            if candidate is None or (skip and candidate.username.lower() == skip.lower()):
                continue
            found.append(candidate)
            if len(found) == limit:
                break
        return found

    async def _with_photo(self, candidate: ProfileCandidate, fetcher: SafeFetcher) -> ProfileCandidate:
        """Attach the profile photo, fetched by numeric account id (never from a URL in the response).
        A photo that can't be fetched leaves the profile itself unaffected."""
        account_id = candidate.public_metadata.get("id")
        if not isinstance(account_id, int):
            return candidate
        try:
            response = await fetcher.get(f"https://{AVATARS}/u/{account_id}?s={PHOTO_SIZE}&v=4", {AVATARS})
        except ConnectorError:
            return candidate
        if response.status_code != 200 or not response.body:
            return candidate
        return ProfileCandidate(**{**candidate.__dict__, "photo": response.body})


def _candidate(data: dict, method: str) -> ProfileCandidate | None:
    login = text_or_none(data.get("login"), 100)
    if not login:
        return None
    metadata = {key: data[key] for key in ("type", "public_repos", "followers", "following", "created_at") if isinstance(data.get(key), (str, int))}
    if isinstance(data.get("id"), int):
        metadata["id"] = data["id"]
    return ProfileCandidate(
        username=login,
        # Built from the confirmed login rather than trusting html_url from the response.
        profile_url=f"https://github.com/{quote(login, safe='')}",
        discovery_method=method,
        display_name=text_or_none(data.get("name"), 255),
        bio=text_or_none(data.get("bio")),
        avatar_url=web_url_or_none(data.get("avatar_url")),
        website_url=web_url_or_none(data.get("blog")),
        location=text_or_none(data.get("location"), 255),
        public_metadata=metadata,
    )
