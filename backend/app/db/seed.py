"""Seed reference data (OSINT sources) for development. Run explicitly: `python -m app.db.seed`.

Idempotent: existing sources (matched by name) are left untouched. Never seeds investigation data.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models import Source, SourceType

DEFAULT_SOURCES: list[dict[str, object]] = [
    {
        "name": "GitHub",
        "source_type": SourceType.CODE_HOSTING,
        "base_url": "https://github.com",
        "description": "Public code hosting profiles.",
    },
    {
        "name": "LinkedIn",
        "source_type": SourceType.SOCIAL_MEDIA,
        "base_url": "https://www.linkedin.com",
        "description": "Public professional profiles, found through web search (never fetched from LinkedIn).",
    },
    {
        "name": "GitLab",
        "source_type": SourceType.CODE_HOSTING,
        "base_url": "https://gitlab.com",
        "description": "Public code hosting profiles.",
    },
    {
        "name": "Reddit",
        "source_type": SourceType.FORUM,
        "base_url": "https://www.reddit.com",
        "description": "Public community / forum profiles.",
    },
    {
        "name": "Generic Website",
        "source_type": SourceType.WEBSITE,
        "base_url": None,
        "description": "Any other public web page referenced as a source.",
    },
]


def seed_sources(db: Session) -> int:
    """Insert missing default sources and return how many were added."""
    existing = set(db.scalars(select(Source.name)))
    new_sources = [Source(**data) for data in DEFAULT_SOURCES if data["name"] not in existing]
    db.add_all(new_sources)
    db.commit()
    return len(new_sources)


if __name__ == "__main__":
    with SessionLocal() as session:
        added = seed_sources(session)
    print(f"Seeded {added} new source(s); {len(DEFAULT_SOURCES) - added} already present.")
