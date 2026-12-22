"""Compliant public-profile connectors for social platforms via indexed web search (SerpApi).

These platforms forbid unauthenticated scraping and require login for direct access. Instead of
bypassing logins or scraping pages, these connectors query publicly indexed search results via
WebSearchConnector and return only public profile URLs, titles, snippets, and search thumbnails.
"""

import re
from urllib.parse import quote, unquote

from app.core.config import get_settings
from app.models import SourceType
from app.osint.base import text_or_none
from app.osint.connectors.web_search import WebSearchConnector
from app.osint.models import ProfileCandidate

_IG_RESERVED = frozenset({"p", "reel", "reels", "stories", "explore", "accounts", "tv", "directory", "about"})
_FB_RESERVED = frozenset({
    "posts", "photos", "videos", "watch", "groups", "events", "pages", "marketplace",
    "share", "sharer", "login", "help", "policies", "privacy", "public", "profile.php",
})
_X_RESERVED = frozenset({"i", "explore", "search", "hashtag", "intent", "home", "login", "signup", "settings", "tos", "privacy"})

_IG_URL = re.compile(r"^https://(?:www\.)?instagram\.com/([A-Za-z0-9._]+)(?:/(?:reels|tagged)?)?/?$", re.IGNORECASE)
_FB_URL = re.compile(
    r"^https://(?:(?:www|m|[a-z]{2}-[a-z]{2})\.)?facebook\.com/(?:people/([^/?#]+)/([0-9]+)|([A-Za-z0-9.]+))/?$",
    re.IGNORECASE,
)
_X_URL = re.compile(r"^https://(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]+)(?:/status/\d+)?/?$", re.IGNORECASE)


class InstagramConnector(WebSearchConnector):
    key = "instagram"
    platform = "Instagram"
    source_name = "Instagram"
    source_type = SourceType.SOCIAL_MEDIA
    site = "instagram.com"
    exact_method = "instagram_search_exact"
    similar_method = "instagram_search_similar"

    def result_limit(self) -> int:
        return get_settings().linkedin_result_limit

    def parse(self, result: dict, username: str) -> ProfileCandidate | None:
        match = _IG_URL.match(str(result.get("link") or "").split("?")[0])
        if not match:
            return None
        handle = unquote(match.group(1))
        if not handle or len(handle) > 100 or handle.lower() in _IG_RESERVED:
            return None
        title = text_or_none(result.get("title"), 300)
        display_name = _clean_social_title(title, ("Instagram", "Instagram photos and videos"))
        return ProfileCandidate(
            username=handle,
            profile_url=f"https://www.instagram.com/{quote(handle, safe='._')}/",
            discovery_method=self.exact_method if handle.lower() == username.lower() else self.similar_method,
            display_name=display_name,
            bio=text_or_none(result.get("snippet"), 1000),
            public_metadata={"indexed_source": "google_serpapi"},
        )


class FacebookConnector(WebSearchConnector):
    key = "facebook"
    platform = "Facebook"
    source_name = "Facebook"
    source_type = SourceType.SOCIAL_MEDIA
    site = "facebook.com"
    exact_method = "facebook_search_exact"
    similar_method = "facebook_search_similar"

    def result_limit(self) -> int:
        return get_settings().linkedin_result_limit

    def parse(self, result: dict, username: str) -> ProfileCandidate | None:
        match = _FB_URL.match(str(result.get("link") or "").split("?")[0])
        if not match:
            return None
        people_name, people_id, direct_handle = match.groups()
        handle = unquote(direct_handle or people_name or "")
        if not handle or len(handle) > 100 or handle.lower() in _FB_RESERVED:
            return None
        profile_url = (
            f"https://www.facebook.com/people/{quote(people_name, safe='-')}/{people_id}/"
            if people_name and people_id
            else f"https://www.facebook.com/{quote(handle, safe='.')}"
        )
        title = text_or_none(result.get("title"), 300)
        display_name = _clean_social_title(title, ("Facebook",))
        return ProfileCandidate(
            username=handle,
            profile_url=profile_url,
            discovery_method=self.exact_method if handle.lower() == username.lower() else self.similar_method,
            display_name=display_name,
            bio=text_or_none(result.get("snippet"), 1000),
            public_metadata={"indexed_source": "google_serpapi"},
        )


class XConnector(WebSearchConnector):
    key = "x"
    platform = "X (Twitter)"
    source_name = "X (Twitter)"
    source_type = SourceType.SOCIAL_MEDIA
    site = "x.com"
    exact_method = "x_search_exact"
    similar_method = "x_search_similar"

    def result_limit(self) -> int:
        return get_settings().linkedin_result_limit

    def parse(self, result: dict, username: str) -> ProfileCandidate | None:
        match = _X_URL.match(str(result.get("link") or "").split("?")[0])
        if not match:
            return None
        handle = unquote(match.group(1))
        if not handle or len(handle) > 100 or handle.lower() in _X_RESERVED:
            return None
        title = text_or_none(result.get("title"), 300)
        display_name = _clean_social_title(title, ("X", "Twitter", "X (formerly Twitter)"))
        return ProfileCandidate(
            username=handle,
            profile_url=f"https://x.com/{quote(handle, safe='_')}",
            discovery_method=self.exact_method if handle.lower() == username.lower() else self.similar_method,
            display_name=display_name,
            bio=text_or_none(result.get("snippet"), 1000),
            public_metadata={"indexed_source": "google_serpapi"},
        )


def _clean_social_title(title: str | None, suffixes: tuple[str, ...]) -> str | None:
    if not title:
        return None
    cleaned = title
    for suffix in suffixes:
        cleaned = re.sub(rf"\s*[|\-–•·]\s*{re.escape(suffix)}\s*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*\(@[^)]+\)\s*$", "", cleaned).strip()
    return cleaned or None
