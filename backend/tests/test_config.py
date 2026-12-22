import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import DEVELOPMENT_JWT_SECRET, Settings


def test_development_secret_refused_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret_key=DEVELOPMENT_JWT_SECRET)


def test_short_secret_refused_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret_key="too-short")


def test_strong_secret_accepted_in_production() -> None:
    assert Settings(environment="production", jwt_secret_key="s" * 48).environment == "production"


def test_openapi_documents_auth_and_routes(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    assert {"Auth", "Investigations", "Inputs", "Sources"} <= {tag["name"] for tag in schema["tags"]}
    assert "/api/v1/investigations/{investigation_id}/inputs/{input_id}" in schema["paths"]
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
