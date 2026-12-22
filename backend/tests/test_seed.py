from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.seed import DEFAULT_SOURCES, seed_sources
from app.models import Investigation, Source


def test_seed_inserts_default_sources(db: Session) -> None:
    assert seed_sources(db) == len(DEFAULT_SOURCES)
    names = set(db.scalars(select(Source.name)))
    assert {"GitHub", "GitLab", "Reddit", "Generic Website"} <= names


def test_seed_is_idempotent(db: Session) -> None:
    seed_sources(db)
    assert seed_sources(db) == 0
    assert db.scalar(select(func.count()).select_from(Source)) == len(DEFAULT_SOURCES)


def test_seed_creates_no_investigation_data(db: Session) -> None:
    seed_sources(db)
    assert db.scalar(select(func.count()).select_from(Investigation)) == 0
