import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

# Point the app at an in-memory SQLite database before it (and its engine) is imported,
# so tests can never touch the development database file.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTO_MIGRATE"] = "false"  # tests build the schema themselves
os.environ["AUTO_DOWNLOAD_MODELS"] = "false"
os.environ["ENVIRONMENT"] = "test"
# Uploaded test images go to a throwaway directory, never backend/storage.
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="reconvision-test-storage-")
# Never send real email from tests, even if backend/.env configures SMTP.
os.environ["SMTP_HOST"] = ""
# OSINT tests route GitHub's exact-user endpoint only; tests of the similar-username search turn it on.
os.environ["GITHUB_SIMILAR_LIMIT"] = "0"
os.environ["GITHUB_TOKEN"] = ""
os.environ["SERPAPI_API_KEY"] = ""  # LinkedIn tests route SerpApi through the fake web with their own key

import pytest  # noqa: E402
from argon2 import PasswordHasher  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.core import rate_limit, security  # noqa: E402
from app.core.security import create_email_verification_token  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.database import create_db_engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import auth_service, otp_service  # noqa: E402
from app.models import Investigation, Source, SourceType, User  # noqa: E402

API = "/api/v1"
DEFAULT_PASSWORD = "CorrectHorse9"

AuthHeaders = dict[str, str]


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    # Production Argon2 parameters cost ~0.1 s per hash; tests only need the same algorithm, not the cost.
    monkeypatch.setattr(security, "_password_hasher", PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1))


@pytest.fixture(autouse=True)
def fresh_rate_limits() -> None:
    # Rate-limit counters are per process; each test starts with none (the limits themselves are tested).
    rate_limit.reset_all()


Outbox = list[tuple[str, str, str]]  # (to, subject, body)


@pytest.fixture(autouse=True)
def outbox(monkeypatch: pytest.MonkeyPatch) -> Iterator[Outbox]:
    """Captures every email instead of sending it; one-time codes start empty for each test."""
    sent: Outbox = []
    monkeypatch.setattr(auth_service, "send_email", lambda to, subject, body, **_: sent.append((to, subject, body)))
    otp_service.reset()
    yield sent
    otp_service.reset()


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


@pytest.fixture(scope="session")
def schema_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the schema once; each test gets a copy (much faster than per-test DDL)."""
    path = tmp_path_factory.mktemp("template") / "schema.db"
    engine = create_db_engine(_sqlite_url(path))
    Base.metadata.create_all(engine)
    engine.dispose()
    return path


@pytest.fixture
def test_engine(tmp_path: Path, schema_template: Path) -> Iterator[Engine]:
    """A fresh, fully-created SQLite database file per test."""
    path = tmp_path / "test.db"
    shutil.copyfile(schema_template, path)
    engine = create_db_engine(_sqlite_url(path))
    yield engine
    engine.dispose()


@pytest.fixture
def db(test_engine: Engine) -> Iterator[Session]:
    with Session(test_engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture
def client(test_engine: Engine) -> Iterator[TestClient]:
    """API client whose requests use the per-test database (each request gets its own session)."""
    make_session = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Iterator[Session]:
        with make_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def register_and_login(client: TestClient) -> Callable[[str], AuthHeaders]:
    def _register_and_login(email: str) -> AuthHeaders:
        account = {
            "first_name": "Test",
            "last_name": "User",
            "username": email.split("@")[0],
            "email": email,
            "verification_token": create_email_verification_token(email),
        }
        response = client.post(f"{API}/auth/register", json={**account, "password": DEFAULT_PASSWORD})
        assert response.status_code == 201, response.text
        token = client.post(f"{API}/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
        return {"Authorization": f"Bearer {token.json()['access_token']}"}

    return _register_and_login


@pytest.fixture
def user_a(register_and_login: Callable[[str], AuthHeaders]) -> AuthHeaders:
    return register_and_login("user.a@example.com")


@pytest.fixture
def user_b(register_and_login: Callable[[str], AuthHeaders]) -> AuthHeaders:
    return register_and_login("user.b@example.com")


# --- ORM-level fixtures (model tests) -------------------------------------------------------------


@pytest.fixture
def user(db: Session) -> User:
    user = User(email="analyst@example.com", password_hash="not-a-real-hash", display_name="Analyst")
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def investigation(db: Session, user: User) -> Investigation:
    investigation = Investigation(owner=user, name="Test investigation")
    db.add(investigation)
    db.commit()
    return investigation


@pytest.fixture
def source(db: Session) -> Source:
    source = Source(name="GitHub", source_type=SourceType.CODE_HOSTING, base_url="https://github.com")
    db.add(source)
    db.commit()
    return source
