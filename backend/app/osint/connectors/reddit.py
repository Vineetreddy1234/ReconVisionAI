from urllib.parse import quote

from app.models import SourceType
from app.osint.base import Connector, web_url_or_none, text_or_none
from app.osint.exceptions import ConnectorError
from app.osint.http import SafeFetcher, raise_for_failure_status
from app.osint.models import FailureReason, ProfileCandidate


class RedditConnector(Connector):
    """Public `about.json` for a user, without login. Reddit frequently answers unauthenticated clients
    with 403/429; those are reported as failures, never worked around."""

    key = "reddit"
    platform = "Reddit"
    source_name = "Reddit"
    source_type = SourceType.FORUM
    allowed_hosts = frozenset({"www.reddit.com"})

    async def discover_username(self, username: str, fetcher: SafeFetcher) -> list[ProfileCandidate]:
        response = await fetcher.get(
            f"https://www.reddit.com/user/{quote(username, safe='')}/about.json",
            self.allowed_hosts,
            headers={"Accept": "application/json"},
        )
        if response.status_code == 404:
            return []
        raise_for_failure_status(response)

        payload = response.json()
        data = payload.get("data") if isinstance(payload, dict) and payload.get("kind") == "t2" else None
        name = text_or_none(data.get("name") if isinstance(data, dict) else None, 100)
        if not isinstance(data, dict) or not name:
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "not a user account object")
        subreddit = data.get("subreddit") if isinstance(data.get("subreddit"), dict) else {}
        metadata = {key: data[key] for key in ("total_karma", "created_utc", "is_suspended") if isinstance(data.get(key), (int, float, bool))}
        return [
            ProfileCandidate(
                username=name,
                profile_url=f"https://www.reddit.com/user/{quote(name, safe='')}",
                discovery_method="reddit_about_json",
                display_name=text_or_none(subreddit.get("title"), 255),
                bio=text_or_none(subreddit.get("public_description")),
                avatar_url=_icon_url(data.get("icon_img")),
                public_metadata=metadata,
            )
        ]


def _icon_url(value: object) -> str | None:
    # Reddit HTML-escapes '&' in icon URLs.
    return web_url_or_none(value.replace("&amp;", "&")) if isinstance(value, str) else None
