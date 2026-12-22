import logging
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import system
from app.api.router import api_router
from app.core.config import DEVELOPMENT_JWT_SECRET, get_settings
from app.core.rate_limit import RateLimitExceeded
from app.services.audit_service import audit_middleware
from app.services.errors import ServiceError

MULTIPART_OVERHEAD_BYTES = 64 * 1024  # form boundaries and part headers around the file

OPENAPI_TAGS = [
    {"name": "system", "description": "Liveness and database health."},
    {"name": "Auth", "description": "Registration, login (JWT bearer tokens) and the current user."},
    {"name": "Investigations", "description": "Investigations owned by the authenticated user."},
    {"name": "Inputs", "description": "Usernames supplied to an investigation (validated, normalized, de-duplicated)."},
    {"name": "Processing", "description": "Prepare inputs for OSINT discovery. No external sources are queried."},
    {"name": "OSINT", "description": "Public profile discovery for an investigation's usernames. Results are potential matches, not identity claims."},
    {"name": "Images", "description": "Authorized image uploads and local face detection. Detected faces are image regions, not identities."},
    {"name": "Visual similarity", "description": "Local face embeddings and similarity search within one investigation. Scores are leads for human verification, never identity."},
    {"name": "Evidence and correlations", "description": "System-generated evidence with provenance, and deterministic correlations between evidence. Every correlation is a potential relationship that requires human verification, never an identity claim."},
    {"name": "Graph and timeline", "description": "Read-only investigation graph and chronological timeline built from stored records. Relationships are leads, never identity."},
    {"name": "Reports", "description": "PDF report and JSON/CSV/XLSX exports generated from stored investigation data. No new discovery, analysis or identity inference."},
    {"name": "Audit", "description": "Read-only, owner-only view of the investigation's append-only audit trail (security/accountability events)."},
    {"name": "Sources", "description": "Active OSINT source reference data."},
]


def _service_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServiceError)
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == status.HTTP_401_UNAUTHORIZED else {}
    if isinstance(exc, RateLimitExceeded):
        headers["Retry-After"] = str(exc.retry_after)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=headers or None)


def _overflow_handler(_request: Request, _exc: Exception) -> JSONResponse:
    # An id or offset beyond SQLite's 64-bit integer range: such a record cannot exist.
    return JSONResponse({"detail": "Not found"}, status_code=status.HTTP_404_NOT_FOUND)


def _unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Details stay in the server log (exception type only here); clients never see internals.
    logging.getLogger("app").error("unhandled_error method=%s error=%s", request.method, type(exc).__name__)
    return JSONResponse({"detail": "Unable to process the request."}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


# API responses are JSON or file downloads, never pages to render: lock everything down. The interactive
# docs load Swagger/ReDoc assets from a CDN, so they get a CSP that allows exactly that.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' "
    "https://cdn.jsdelivr.net https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly; connect-src 'self'; worker-src blob:; frame-ancestors 'none'"
)
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


async def _security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("X-Frame-Options", "DENY")
    headers.setdefault("Referrer-Policy", "no-referrer")
    headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
    headers.setdefault("Content-Security-Policy", DOCS_CSP if request.url.path.startswith(DOCS_PATHS) else API_CSP)
    if get_settings().hsts_enabled:
        headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


def _validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Same shape as FastAPI's default, minus `input`/`ctx`, which would echo submitted values (e.g. passwords).
    errors = [{"loc": err["loc"], "msg": err["msg"], "type": err["type"]} for err in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


def _configure_app_logging() -> None:
    # Uvicorn only configures its own loggers; give ours (app.*) an INFO handler once.
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)


async def _limit_upload_size(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Refuse oversized image uploads from Content-Length, before the multipart body is parsed.
    (Bodies without Content-Length are still capped when the file is read.)"""
    if request.method == "POST" and request.url.path.endswith("/images"):
        limit_mb = get_settings().max_image_size_mb
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit_mb * 1024 * 1024 + MULTIPART_OVERHEAD_BYTES:
            return JSONResponse({"detail": f"Images must be at most {limit_mb} MB"}, status_code=413)
    return await call_next(request)


def _download_missing_models() -> None:
    from app.cv.fetch_models import DOWNLOADED_MODELS, fetch, is_installed  # noqa: PLC0415 - only when enabled

    log = logging.getLogger("app")
    for model in DOWNLOADED_MODELS:
        if is_installed(model):
            continue
        log.info("model_download_started model=%s", model.name)
        try:
            log.info("model_download %s", fetch(model))
        except (OSError, RuntimeError) as exc:
            log.warning("model_download_failed model=%s error=%s (run: python -m app.cv.fetch_models)", model.name, exc)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.auto_migrate:
        from app.db.migrate import upgrade_database  # noqa: PLC0415 - only when enabled

        upgrade_database()  # before serving: requests need the tables
    if settings.auto_download_models:
        # In the background: the app works meanwhile; face matching reports "not installed" until it finishes.
        threading.Thread(target=_download_missing_models, name="model-download", daemon=True).start()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    _configure_app_logging()
    app = FastAPI(title=settings.app_name, version=settings.app_version, openapi_tags=OPENAPI_TAGS, lifespan=_lifespan)

    # Innermost first: upload size check, then auditing (sees the final status), then security headers;
    # CORS stays the outermost layer so browsers can read every response, including 413 and 429.
    app.add_middleware(BaseHTTPMiddleware, dispatch=_limit_upload_size)
    app.add_middleware(BaseHTTPMiddleware, dispatch=audit_middleware)
    app.add_middleware(BaseHTTPMiddleware, dispatch=_security_headers)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )
    app.add_exception_handler(ServiceError, _service_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(OverflowError, _overflow_handler)
    app.add_exception_handler(Exception, _unexpected_error_handler)
    if settings.environment == "development" and settings.jwt_secret_key == DEVELOPMENT_JWT_SECRET:
        logging.getLogger("app").warning("Using the development JWT secret; set JWT_SECRET_KEY before deploying")

    app.include_router(system.router)
    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
