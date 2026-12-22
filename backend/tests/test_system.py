from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.database import create_db_engine, get_db
from app.main import app


def test_root_returns_app_info(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"name": "ReconVision AI", "version": "0.1.0", "status": "running"}


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200


def test_health_response_contains_status(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body == {"status": "healthy", "database": "connected", "schema": "loaded"}


def test_health_reports_unmigrated_schema(client: TestClient) -> None:
    empty_engine = create_db_engine("sqlite://")

    def empty_db() -> Iterator[Session]:
        with Session(empty_engine) as session:
            yield session

    previous = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = empty_db
    try:
        body = client.get("/health").json()
    finally:
        app.dependency_overrides[get_db] = previous
    assert body == {"status": "healthy", "database": "connected", "schema": "not_migrated"}


def test_health_does_not_expose_database_location(client: TestClient) -> None:
    assert "sqlite" not in client.get("/health").text.lower()


def test_cors_allows_vite_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in response.headers
