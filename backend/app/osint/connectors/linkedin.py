"""LinkedIn profiles found through web search (see web_search.py), never by contacting LinkedIn.

LinkedIn offers no public profile-search API and forbids automated access to its pages, so only what a
search engine has indexed under linkedin.com/in is read: the public profile URL, the name and headline from
the result title, the snippet, and a thumbnail when the search engine has one.
"""

import re
from urllib.parse import quote, unquote

from app.core.config import get_settings
from app.models import SourceType
from app.osint.base import text_or_none
from app.osint.connectors.web_search import WebSearchConnector, name_or_username
from app.osint.models import ProfileCandidate

EXACT = "linkedin_search_exact"  # the profile's public URL slug is the searched username
SIMILAR = "linkedin_search_similar"

# https://www.linkedin.com/in/<slug>/ or a country subdomain (in., uk., ...); anything else is ignored.
PROFILE_URL = re.compile(r"^https://(?:[a-z]{2,3}\.|www\.)?linkedin\.com/in/([^/?#]+)/?$", re.IGNORECASE)

search_query = name_or_username  # kept as a module-level name for callers and tests


class LinkedInConnector(WebSearchConnector):
    key = "linkedin"
    platform = "LinkedIn"
    source_name = "LinkedIn"
    source_type = SourceType.SOCIAL_MEDIA
    site = "linkedin.com/in"
    exact_method = EXACT
    similar_method = SIMILAR

    def result_limit(self) -> int:
        return get_settings().linkedin_result_limit

    def parse(self, result: dict, username: str) -> ProfileCandidate | None:
        match = PROFILE_URL.match(str(result.get("link") or ""))
        if not match:
            return None
        slug = unquote(match.group(1))
        if not slug or len(slug) > 100:
            return None
        name, headline = _split_title(text_or_none(result.get("title"), 300))
        return ProfileCandidate(
            username=slug,
            # Rebuilt from the slug, so every country subdomain maps to one canonical public URL.
            profile_url=f"https://www.linkedin.com/in/{quote(slug, safe='-_')}",
            discovery_method=EXACT if slug.lower() == username.lower() else SIMILAR,
            display_name=name,
            bio=text_or_none(result.get("snippet"), 1000),
            public_metadata={"headline": headline} if headline else {},
        )


def _split_title(title: str | None) -> tuple[str | None, str | None]:
    """'Daman Reddy - Engineer - Acme | LinkedIn' -> ('Daman Reddy', 'Engineer - Acme')."""
    if not title:
        return None, None
    title = re.sub(r"\s*[|\-–]\s*LinkedIn\s*$", "", title)
    name, _, headline = title.partition(" - ")
    return (name.strip() or None), (headline.strip() or None)
