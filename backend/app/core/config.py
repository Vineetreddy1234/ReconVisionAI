from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEVELOPMENT_JWT_SECRET = "change-me-for-development-only-not-a-real-secret"


class Settings(BaseSettings):
    """Application settings loaded from environment variables / backend/.env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ReconVision AI"
    app_version: str = "0.1.0"
    environment: str = "development"
    database_url: str = "sqlite:///./reconvision.db"
    # On startup: create missing tables / apply new migrations (alembic upgrade head), and download the
    # face-recognition model in the background if it is missing. Tests switch both off.
    auto_migrate: bool = True
    auto_download_models: bool = True
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8081",
        "http://127.0.0.1:8081",
    ]

    jwt_secret_key: str = DEVELOPMENT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # OSINT discovery (Phase 5). Connector keys come from app/osint/registry.py.
    # Reddit is implemented but off by default: it refuses unauthenticated clients (HTTP 403).
    # GitHub and LinkedIn by default; gitlab, codeberg, devto, keybase and reddit are implemented and can be
    # re-enabled here. Investigators choose among the enabled ones for each discovery run.
    osint_enabled_connectors: list[str] = ["github", "linkedin"]
    osint_request_timeout_seconds: float = 10.0
    # Optional free personal access token (no scopes needed): raises GitHub's limits from 60 lookups and
    # 10 searches per hour/minute to 5,000 and 30. Sent only to api.github.com, never logged.
    github_token: str = ""
    # At most this many GitHub accounts per username, the exact one included; the rest come from GitHub's
    # user search for logins containing the username (0 = exact account only).
    github_similar_limit: int = 20
    # LinkedIn is searched through SerpApi (Google results for site:linkedin.com/in); free plan at serpapi.com.
    # Without a key LinkedIn is offered but disabled. Sent only to serpapi.com, never logged.
    serpapi_api_key: str = ""
    # LinkedIn results per username (max 20). Google serves 10 per search, so above 10 uses 2 SerpApi searches.
    linkedin_result_limit: int = 10
    # Cosine similarity at or above which a profile photo's face counts as a match for an uploaded face.
    # 0.363 is the threshold OpenCV publishes for SFace ("same face").
    face_match_threshold: float = 0.363
    osint_max_concurrency: int = 4

    # Images (Phase 6). Files live under storage_dir (outside anything web-served), never in SQLite.
    storage_dir: str = "storage"
    max_image_size_mb: int = 10
    max_image_dimension: int = 8000  # per side, in pixels
    max_image_pixels: int = 40_000_000  # width x height, checked before decoding

    # Correlation engine (Phase 8). Stored similarity results scoring at least this (cosine) become
    # VISUAL_SIMILARITY correlations. A filter for what is worth a human look, not an identity threshold.
    correlation_similarity_threshold: float = Field(default=0.5, ge=0.0, le=1.0)

    # Email: one-time codes for sign-up and password reset, sent over SMTP. Without SMTP_HOST,
    # development and test print the email (including the code) to the server log instead.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # defaults to SMTP_USERNAME
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_timeout_seconds: float = 10.0

    # Security (Phase 11). In-memory sliding windows, per process (reset on restart).
    login_max_failures_per_account: int = 5  # failed sign-ins for one account (by email or username) ...
    login_max_failures_per_ip: int = 20  # ... or from one IP address ...
    login_failure_window_seconds: int = 300  # ... within this window -> 429 until older failures age out
    auth_requests_per_ip: int = 20  # sign-up code/verify/register and password forgot/reset, per IP ...
    auth_request_window_seconds: int = 600  # ... per window
    uploads_per_minute: int = 60  # per user
    discoveries_per_minute: int = 10  # per user (each run contacts external sources)
    similarity_searches_per_minute: int = 60  # per user
    reports_per_10_minutes: int = 20  # report generations per user
    report_downloads_per_minute: int = 120  # per user
    # Strict-Transport-Security is only sent when the API is actually served over HTTPS.
    hsts_enabled: bool = False

    @model_validator(mode="after")
    def _reject_wildcard_cors(self) -> "Settings":
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list the web app origins explicitly; '*' is not allowed")
        return self

    @model_validator(mode="after")
    def _require_real_secret_outside_development(self) -> "Settings":
        if self.environment in ("development", "test"):
            return self
        if self.jwt_secret_key == DEVELOPMENT_JWT_SECRET or len(self.jwt_secret_key.encode()) < 32:
            raise ValueError("JWT_SECRET_KEY must be a random value of at least 32 bytes outside development")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
