from urllib.parse import quote

from app.models import SourceType
from app.osint.base import Connector, web_url_or_none, text_or_none
from app.osint.exceptions import ConnectorError
from app.osint.http import SafeFetcher, raise_for_failure_status
from app.osint.models import FailureReason, ProfileCandidate


class GitLabConnector(Connector):
    """Public users API on gitlab.com, unauthenticated. An empty list means no such user."""

    key = "gitlab"
    platform = "GitLab"
    source_name = "GitLab"
    source_type = SourceType.CODE_HOSTING
    allowed_hosts = frozenset({"gitlab.com"})

    async def discover_username(self, username: str, fetcher: SafeFetcher) -> list[ProfileCandidate]:
        response = await fetcher.get(
            f"https://gitlab.com/api/v4/users?username={quote(username, safe='')}", self.allowed_hosts
        )
        if response.status_code == 404:
            return []
        raise_for_failure_status(response)

        users = response.json()
        if not isinstance(users, list):
            raise ConnectorError(FailureReason.INVALID_RESPONSE, "expected a list of users")
        candidates = []
        for user in users:
            login = text_or_none(user.get("username") if isinstance(user, dict) else None, 255)
            if not login or login.lower() != username.lower():
                continue  # only an exact username match counts
            candidates.append(
                ProfileCandidate(
                    username=login,
                    profile_url=f"https://gitlab.com/{quote(login, safe='')}",
                    discovery_method="gitlab_users_api",
                    display_name=text_or_none(user.get("name"), 255),
                    avatar_url=web_url_or_none(user.get("avatar_url")),
                    public_metadata={key: user[key] for key in ("state", "locked") if isinstance(user.get(key), (str, bool))},
                )
            )
        return candidates
