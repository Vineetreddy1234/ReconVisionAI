from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.seed import seed_sources
from app.models import Source
from tests.conftest import API, AuthHeaders

SOURCES = f"{API}/sources"


def test_sources_returns_seeded_active_sources(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    seed_sources(db)
    response = client.get(SOURCES, headers=user_a)
    assert response.status_code == 200
    assert {source["name"] for source in response.json()} == {"GitHub", "LinkedIn", "GitLab", "Reddit", "Generic Website"}
    assert set(response.json()[0]) == {"id", "name", "source_type", "base_url", "description"}


def test_inactive_sources_hidden(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    seed_sources(db)
    db.scalars(select(Source).where(Source.name == "Reddit")).one().is_active = False
    db.commit()
    names = {source["name"] for source in client.get(SOURCES, headers=user_a).json()}
    assert names == {"GitHub", "LinkedIn", "GitLab", "Generic Website"}


def test_sources_require_auth(client: TestClient) -> None:
    assert client.get(SOURCES).status_code == 401
