"""Security regression tests: authentication, authorization matrix and IDOR, validation, abuse limits,
headers, CORS, configuration, error leakage, file containment (path traversal, symlink/junction escape)."""

import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.config import DEVELOPMENT_JWT_SECRET, Settings, get_settings
from app.core.security import create_access_token, create_email_verification_token
from app.cv.storage import ImageStorage
from app.main import app
from app.services import investigation_service
from tests.conftest import API, AuthHeaders
from tests.image_fixtures import face_jpeg

INV = "/api/v1/investigations/{investigation_id}"


def me(client: TestClient, headers: AuthHeaders) -> int:
    return client.get(f"{API}/auth/me", headers=headers).json()["id"]


def bearer(token: str) -> AuthHeaders:
    return {"Authorization": f"Bearer {token}"}


# --- JWT ---------------------------------------------------------------------------------------------


def test_jwt_validation(client: TestClient, user_a: AuthHeaders) -> None:
    uid = me(client, user_a)
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": str(uid), "iat": now, "exp": now + timedelta(minutes=5), "type": "access"}
    bad_tokens = {
        "expired": create_access_token(uid, timedelta(seconds=-1)),
        "malformed": "not-a-jwt",
        "bad signature": jwt.encode(claims, "another-secret-of-sufficient-length-123456", algorithm="HS256"),
        "alg none": jwt.encode(claims, key=None, algorithm="none"),
        "wrong algorithm": jwt.encode(claims, settings.jwt_secret_key, algorithm="HS512"),
        "wrong type": create_email_verification_token("user.a@example.com"),
        "no exp": jwt.encode({k: v for k, v in claims.items() if k != "exp"}, settings.jwt_secret_key, algorithm="HS256"),
        "unknown user": create_access_token(999_999),
    }
    for name, token in bad_tokens.items():
        response = client.get(f"{API}/auth/me", headers=bearer(token))
        assert response.status_code == 401, name
        assert response.json() == {"detail": "Not authenticated"} and response.headers["www-authenticate"] == "Bearer"
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/auth/me", headers=bearer(jwt.encode(claims, settings.jwt_secret_key, algorithm="HS256"))).status_code == 200


def test_login_does_not_reveal_which_accounts_exist(client: TestClient, user_a: AuthHeaders) -> None:
    wrong = client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "Wrong-password-9"})
    unknown = client.post(f"{API}/auth/login", json={"email": "ghost@example.com", "password": "Wrong-password-9"})
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
    assert "password_hash" not in client.get(f"{API}/auth/me", headers=user_a).text


# --- Authorization matrix and IDOR -----------------------------------------------------------------

BODIES = {
    ("POST", f"{INV}/inputs"): {"input_type": "USERNAME", "input_value": "probe"},
    ("PATCH", INV): {"name": "Taken"},
    ("POST", f"{INV}/faces/{{face_id}}/similarity"): {"top_k": 5},
    ("PATCH", f"{INV}/evidence/{{evidence_id}}"): {"status": "ACCEPTED"},
    ("PATCH", f"{INV}/correlations/{{correlation_id}}"): {"status": "ACCEPTED"},
    ("POST", f"{INV}/reports"): {"format": "json"},
}


def owned_resources(client: TestClient, headers: AuthHeaders, name: str) -> dict[str, int]:
    """An investigation with one of everything, created through the API."""
    inv = client.post(f"{API}/investigations", json={"name": name}, headers=headers).json()["id"]
    url = f"{API}/investigations/{inv}"
    input_id = client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": f"{name}x"}, headers=headers).json()["id"]
    image_id = client.post(f"{url}/images", files={"file": ("p.jpg", face_jpeg(2), "image/jpeg")}, headers=headers).json()["id"]
    face_id = client.get(f"{url}/faces", headers=headers).json()[0]["id"]
    client.post(f"{url}/faces/{face_id}/similarity", json={"top_k": 5}, headers=headers)
    client.post(f"{url}/correlations/process", headers=headers)
    evidence_id = client.get(f"{url}/evidence", headers=headers).json()["items"][0]["id"]
    correlation_id = client.get(f"{url}/correlations", headers=headers).json()["items"][0]["id"]
    report_id = client.post(f"{url}/reports", json={"format": "json"}, headers=headers).json()["id"]
    return {"investigation_id": inv, "input_id": input_id, "image_id": image_id, "face_id": face_id,
            "evidence_id": evidence_id, "correlation_id": correlation_id, "report_id": report_id, "profile_id": 999_999}  # fmt: skip


def investigation_operations() -> list[tuple[str, str]]:
    paths = app.openapi()["paths"]
    return sorted((method.upper(), path) for path, ops in paths.items() if path.startswith(INV) for method in ops)


def call(client: TestClient, method: str, template: str, ids: dict[str, int], headers: AuthHeaders | None) -> int:
    url = template.format(**ids)
    if (method, template) == ("POST", f"{INV}/images"):
        return client.post(url, files={"file": ("x.jpg", face_jpeg(1), "image/jpeg")}, headers=headers).status_code
    return client.request(method, url, json=BODIES.get((method, template)), headers=headers).status_code


def test_every_investigation_operation_requires_ownership(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    ids = owned_resources(client, user_a, "alpha")
    operations = investigation_operations()
    assert len(operations) >= 35
    for method, template in operations:
        assert call(client, method, template, ids, None) == 401, (method, template)
        assert call(client, method, template, ids, user_b) == 404, (method, template)
    # The owner still has everything (the probes above changed nothing).
    assert client.get(f"{API}/investigations/{ids['investigation_id']}", headers=user_a).json()["name"] == "alpha"


def test_child_ids_from_another_users_investigation_are_not_reachable(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    theirs = owned_resources(client, user_b, "bravo")
    mine = client.post(f"{API}/investigations", json={"name": "mine"}, headers=user_a).json()["id"]
    probes = {**theirs, "investigation_id": mine}  # my investigation, their record ids
    for method, template in investigation_operations():
        if any(f"{{{p}}}" in template for p in ("input_id", "image_id", "face_id", "evidence_id", "correlation_id", "report_id")):
            assert call(client, method, template, probes, user_a) == 404, (method, template)
    their_url = f"{API}/investigations/{theirs['investigation_id']}"
    assert client.get(f"{their_url}/reports/{theirs['report_id']}/download", headers=user_b).status_code == 200  # still theirs


# --- Validation ------------------------------------------------------------------------------------


def test_out_of_range_and_invalid_parameters_fail_cleanly(client: TestClient, user_a: AuthHeaders) -> None:
    inv = client.post(f"{API}/investigations", json={"name": "v"}, headers=user_a).json()["id"]
    url = f"{API}/investigations/{inv}"
    huge = "9" * 25
    assert client.get(f"{API}/investigations/{huge}", headers=user_a).json() == {"detail": "Not found"}
    assert client.get(f"{url}/reports/{huge}/download", headers=user_a).status_code == 404
    for path, params in [
        ("/api/v1/investigations", {"offset": 10**7}), ("/api/v1/investigations", {"limit": 0}), ("/api/v1/investigations", {"limit": 101}),
        (f"{url}/timeline", {"page": 10**6}), (f"{url}/timeline", {"page_size": 100_000_000}), (f"{url}/timeline", {"event_type": "DROP TABLE"}),
        (f"{url}/evidence", {"evidence_type": "TEXT"}), (f"{url}/graph", {"node_types": "embedding"}), (f"{url}/audit-logs", {"category": "x"}),
        (f"{url}/timeline", {"from": "yesterday"}),
    ]:  # fmt: skip
        assert client.get(path, params=params, headers=user_a).status_code == 422, (path, params)
    assert client.get(f"{API}/investigations/not-an-id", headers=user_a).status_code == 422
    assert client.post(f"{API}/investigations", json={"name": "x" * 10_000}, headers=user_a).status_code == 422


def test_unexpected_errors_reveal_nothing(client: TestClient, user_a: AuthHeaders, monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*_args, **_kwargs):  # noqa: ANN002, ANN003, ANN202
        raise RuntimeError("SELECT secret FROM users -- C:\\srv\\reconvision.db JWT_SECRET_KEY")

    monkeypatch.setattr(investigation_service, "list_investigations", explode)
    with TestClient(app, raise_server_exceptions=False) as raw:
        response = raw.get(f"{API}/investigations", headers=user_a)
    assert response.status_code == 500 and response.json() == {"detail": "Unable to process the request."}
    for leak in ("SELECT", "reconvision.db", "JWT_SECRET", "Traceback", "RuntimeError"):
        assert leak not in response.text


# --- Abuse protection ------------------------------------------------------------------------------


def test_login_lockout_per_account_and_per_ip(client: TestClient, user_a: AuthHeaders) -> None:
    limit = get_settings().login_max_failures_per_account
    for _ in range(limit):
        assert client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "Wrong-pass-1"}).status_code == 401
    locked = client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "CorrectHorse9"})
    assert locked.status_code == 429 and int(locked.headers["retry-after"]) > 0  # even the right password waits
    assert "account" not in locked.json()["detail"].lower()
    other = client.post(f"{API}/auth/login", json={"email": "ghost@example.com", "password": "Wrong-pass-1"})
    assert other.status_code == 401  # other accounts are unaffected until the IP limit

    rate_limit.reset_all()
    for i in range(get_settings().login_max_failures_per_ip):
        client.post(f"{API}/auth/login", json={"email": f"spray{i}@example.com", "password": "Wrong-pass-1"})
    assert client.post(f"{API}/auth/login", json={"email": "fresh@example.com", "password": "Wrong-pass-1"}).status_code == 429


def test_successful_login_clears_the_account_counter(client: TestClient, user_a: AuthHeaders) -> None:
    for _ in range(get_settings().login_max_failures_per_account - 1):
        client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "Wrong-pass-1"})
    assert client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "CorrectHorse9"}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "Wrong-pass-1"}).status_code == 401


def test_sliding_window_ages_out() -> None:
    window = rate_limit.SlidingWindow()
    for t in range(3):
        window.hit("k", now=100.0 + t)
    assert window.retry_after("k", limit=3, window=60, now=105.0) == 55
    assert window.retry_after("k", limit=3, window=60, now=160.0) == 0  # the oldest event has aged out


def test_registration_endpoints_are_limited_per_ip(client: TestClient) -> None:
    for _ in range(get_settings().auth_requests_per_ip):
        client.post(f"{API}/auth/register/verify-code", json={"email": "x@example.com", "code": "000000"})
    blocked = client.post(f"{API}/auth/register/verify-code", json={"email": "x@example.com", "code": "000000"})
    assert blocked.status_code == 429 and "retry-after" in blocked.headers


def test_expensive_actions_are_limited_per_user(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "reports_per_10_minutes", 2)
    inv = client.post(f"{API}/investigations", json={"name": "r"}, headers=user_a).json()["id"]
    url = f"{API}/investigations/{inv}/reports"
    assert [client.post(url, json={"format": "json"}, headers=user_a).status_code for _ in range(3)] == [201, 201, 429]
    theirs = client.post(f"{API}/investigations", json={"name": "b"}, headers=user_b).json()["id"]
    assert client.post(f"{API}/investigations/{theirs}/reports", json={"format": "json"}, headers=user_b).status_code == 201  # per user


# --- Headers, CORS, configuration --------------------------------------------------------------------


def test_security_headers(client: TestClient, user_a: AuthHeaders) -> None:
    for response in (client.get("/health"), client.get(f"{API}/investigations", headers=user_a), client.get(f"{API}/investigations")):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["content-security-policy"].startswith("default-src 'none'")
        assert "strict-transport-security" not in response.headers  # plain-HTTP development: no HSTS
    docs = client.get("/docs")
    assert "cdn.jsdelivr.net" in docs.headers["content-security-policy"] and "frame-ancestors 'none'" in docs.headers["content-security-policy"]


def test_hsts_only_when_enabled(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "hsts_enabled", True)
    assert client.get("/health").headers["strict-transport-security"].startswith("max-age=")


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    allowed = client.options(f"{API}/investigations", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    denied = client.options(f"{API}/investigations", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers
    assert "access-control-allow-credentials" not in allowed.headers


def test_configuration_is_validated() -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(cors_origins=["*"])
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(environment="production", jwt_secret_key=DEVELOPMENT_JWT_SECRET)
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(environment="production", jwt_secret_key="short")
    assert Settings(environment="production", jwt_secret_key="x" * 48).environment == "production"


# --- Files -------------------------------------------------------------------------------------------


def _link_dir(link: Path, target: Path) -> None:
    """A directory symlink, or on Windows without symlink rights, a junction (same escape risk)."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        import _winapi  # noqa: PLC0415 - Windows only

        _winapi.CreateJunction(str(target), str(link))


def test_storage_paths_cannot_escape_the_root(tmp_path: Path) -> None:
    root, outside = tmp_path / "storage", tmp_path / "outside"
    (root / "reports").mkdir(parents=True)
    outside.mkdir()
    (outside / "secret.pdf").write_bytes(b"%PDF- not yours")
    _link_dir(root / "reports" / "inv-1", outside)
    storage = ImageStorage(root)
    for relative in ("../outside/secret.pdf", "reports/inv-1/secret.pdf", "/etc/passwd", "C:/Windows/win.ini", "reports/../../outside/secret.pdf"):
        with pytest.raises(ValueError, match="escapes"):
            storage.path(relative)
    for area, ext in (("images", "pdf"), ("reports", "exe"), ("../x", "pdf")):
        with pytest.raises(ValueError):
            storage.save(b"x", "inv-1", ext, area=area)
    with pytest.raises(ValueError):
        storage.save(b"x", "../inv", "pdf", area="reports")
    shutil.rmtree(root / "reports" / "inv-1", ignore_errors=True)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("drawing.jpg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
        ("page.png", b"<!doctype html><script>alert(1)</script>"),
        ("doc.jpg", b"%PDF-1.4 fake"),
        ("archive.webp", b"PK\x03\x04 zip"),
        ("program.jpg", b"MZ\x90\x00 executable"),
        ("broken.jpg", face_jpeg(1)[:200]),
    ],
)
def test_uploads_are_validated_by_content_not_name(client: TestClient, user_a: AuthHeaders, name: str, data: bytes) -> None:
    inv = client.post(f"{API}/investigations", json={"name": "u"}, headers=user_a).json()["id"]
    response = client.post(f"{API}/investigations/{inv}/images", files={"file": (name, data, "image/jpeg")}, headers=user_a)
    assert response.status_code == 422
    assert client.get(f"{API}/investigations/{inv}/images", headers=user_a).json()["total"] == 0


def test_no_vectors_or_paths_in_api_responses(client: TestClient, user_a: AuthHeaders) -> None:
    ids = owned_resources(client, user_a, "leak")
    url = f"{API}/investigations/{ids['investigation_id']}"
    for path in ("/images", f"/images/{ids['image_id']}", f"/images/{ids['image_id']}/faces", "/faces", f"/faces/{ids['face_id']}/similarity",
                 "/graph", "/evidence", "/reports", "/timeline", "/audit-logs"):  # fmt: skip
        text = client.get(f"{url}{path}", headers=user_a).text
        for leak in ('"vector"', "file_path", "images/inv-", "reports/inv-", "storage"):
            assert leak not in text, (path, leak)


def test_codes_are_never_logged_outside_development(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    from app.core import mailer  # noqa: PLC0415
    from app.services.errors import ServiceUnavailableError  # noqa: PLC0415

    monkeypatch.setattr(get_settings(), "environment", "production")
    monkeypatch.setattr(get_settings(), "smtp_host", "")
    with pytest.raises(ServiceUnavailableError):
        mailer.send_email("someone@example.com", "123456 is your code", "Your code is 123456")
    assert "123456" not in caplog.text and "someone@example.com" not in caplog.text
