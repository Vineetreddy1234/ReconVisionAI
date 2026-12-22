"""Code-level security checks for ReconVision AI. Each check re-reads the code on every run, so a finding
disappears when the code is fixed and comes back if it regresses. Nothing here is hard-coded as a result."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
MOBILE = ROOT / "mobile"

# The endpoints that are meant to work without signing in (sign-up, sign-in, password reset, health).
EXPECTED_PUBLIC = {
    ("GET", "/"), ("GET", "/health"), ("GET", "/api/v1/auth/username-available"),
    ("POST", "/api/v1/auth/register/send-code"), ("POST", "/api/v1/auth/register/verify-code"),
    ("POST", "/api/v1/auth/register"), ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/password/forgot"),
    ("POST", "/api/v1/auth/password/verify-code"), ("POST", "/api/v1/auth/password/reset"),
}  # fmt: skip


@dataclass
class Finding:
    id: str
    title: str
    severity: str  # Critical / High / Medium / Low / Info
    category: str
    location: str
    evidence: str
    impact: str
    recommendation: str
    source: str = "Code review"
    references: list[str] = field(default_factory=list)


@dataclass
class Control:
    """A security measure that was verified to be in place (reported so the review is balanced)."""

    name: str
    evidence: str


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def line_of(path: Path, pattern: str) -> str:
    for number, line in enumerate(read(path).splitlines(), start=1):
        if re.search(pattern, line):
            return f"{path.relative_to(ROOT).as_posix()}:{number}"
    return path.relative_to(ROOT).as_posix()


def endpoint_inventory() -> list[dict]:
    """Every API operation and whether it requires a signed-in user (from the app's own OpenAPI schema)."""
    import os  # noqa: PLC0415
    import sys  # noqa: PLC0415

    sys.path.insert(0, str(BACKEND))
    previous = os.getcwd()
    os.chdir(BACKEND)  # the app reads backend/.env relative to the working directory
    try:
        from app.main import app  # noqa: PLC0415
    finally:
        os.chdir(previous)

    rows = []
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            public = not operation.get("security")
            rows.append({
                "method": method.upper(), "path": path, "auth": "Public" if public else "Bearer token",
                "expected": (method.upper(), path) in EXPECTED_PUBLIC if public else True,
                "summary": operation.get("summary", ""), "tags": ", ".join(operation.get("tags", [])),
            })  # fmt: skip
    return sorted(rows, key=lambda r: (r["path"], r["method"]))


def run_checks(endpoints: list[dict]) -> tuple[list[Finding], list[Control]]:
    findings: list[Finding] = []
    controls: list[Control] = []
    config = BACKEND / "app/core/config.py"
    security = BACKEND / "app/core/security.py"
    dependencies = BACKEND / "app/core/dependencies.py"
    schemas = BACKEND / "app/schemas/auth.py"
    main = BACKEND / "app/main.py"
    session_web = FRONTEND / "src/services/session.ts"
    session_mobile = MOBILE / "services/session.ts"

    # --- Endpoint access -----------------------------------------------------------------------------
    unexpected = [e for e in endpoints if e["auth"] == "Public" and not e["expected"]]
    for endpoint in unexpected:
        findings.append(Finding(
            "SEC-AUTH-PUBLIC", f"Endpoint without authentication: {endpoint['method']} {endpoint['path']}", "High",
            "Access control", endpoint["path"], "The OpenAPI schema lists no security requirement for this operation.",
            "Anyone who can reach the API can call it without signing in.",
            "Add the CurrentUser dependency, or add it to EXPECTED_PUBLIC in checks.py if it is meant to be public.",
        ))  # fmt: skip
    if not unexpected:
        public = sum(e["auth"] == "Public" for e in endpoints)
        controls.append(Control("Authentication on every non-auth endpoint",
                                f"{len(endpoints) - public} of {len(endpoints)} operations require a bearer token; the {public} public ones "
                                "are exactly sign-up, sign-in, password reset, the username check and health."))  # fmt: skip

    # --- Session token storage -------------------------------------------------------------------------
    if re.search(r"localStorage\.setItem\(\s*TOKEN_KEY", read(session_web)):
        findings.append(Finding(
            "SEC-WEB-TOKEN", "Web app keeps the access token in localStorage", "Medium", "Session management",
            line_of(session_web, r"localStorage\.setItem"),
            "frontend/src/services/session.ts stores the JWT with localStorage.setItem (the file's own comment notes any script on the page can read it).",
            "If an XSS bug ever lets script run on the page, it can read the token and use the account until the token expires (60 min).",
            "Keep the strict Content-Security-Policy; consider an HttpOnly, SameSite cookie for the web session, or shorter-lived tokens with refresh.",
            references=["OWASP ASVS V3.2", "CWE-922"],
        ))  # fmt: skip
    if "SecureStore" in read(session_mobile):
        controls.append(Control("Mobile token in the device keystore", "mobile/services/session.ts uses expo-secure-store (Android Keystore / iOS Keychain)."))

    # --- Token revocation ------------------------------------------------------------------------------
    revocation = re.search(r"password_changed_at|token_version|tokens_valid_after|revoked", read(security) + read(dependencies))
    if not revocation:
        minutes = re.search(r"access_token_expire_minutes:\s*int\s*=\s*(\d+)", read(config))
        findings.append(Finding(
            "SEC-JWT-REVOKE", "Signed-in sessions are not ended by a password change, reset or log out", "Medium", "Session management",
            line_of(security, r"def decode_access_token|def create_access_token"),
            "Access tokens are stateless JWTs; nothing records a password change or logout, so earlier tokens are still accepted.",
            f"A stolen or forgotten-elsewhere session stays valid for up to {minutes.group(1) if minutes else '?'} minutes after the "
            "password is changed or reset, which is when a user most needs it to end.",
            "Store a per-user 'tokens valid after' time (or token version), set it on password change/reset and on 'log out everywhere', and reject older tokens.",
            references=["OWASP ASVS V3.3", "CWE-613"],
        ))  # fmt: skip

    # --- Email change ----------------------------------------------------------------------------------
    request_schema = re.search(r"class EmailChangeRequest\(BaseModel\):(.*?)\n\n", read(schemas), re.S)
    if request_schema and "password" not in request_schema.group(1):
        findings.append(Finding(
            "SEC-EMAIL-REAUTH", "Changing the account email does not ask for the password", "Low", "Account management",
            line_of(schemas, r"class EmailChangeRequest"),
            "EmailChangeRequest takes only new_email; the change is confirmed by a code sent to the new address.",
            "Someone with brief access to a signed-in browser could move the account to an email they control, then reset the password.",
            "Ask for the current password (or a code sent to the current address) before sending the change code.",
            references=["OWASP ASVS V2.5"],
        ))  # fmt: skip

    # --- Reset token reuse -----------------------------------------------------------------------------
    if 'RESET_TOKEN = "password_reset"' in read(BACKEND / "app/services/auth_service.py") and "jti" not in read(security):
        findings.append(Finding(
            "SEC-RESET-REUSE", "Password-reset token can be used more than once within 30 minutes", "Low", "Authentication",
            line_of(BACKEND / "app/services/auth_service.py", r"def reset_password"),
            "The reset token from /auth/password/verify-code is a signed JWT checked only for purpose, email and expiry.",
            "Whoever holds the token (e.g. from a shared device's memory) could set the password again until it expires.",
            "Add a one-time id (jti) to the token and mark it used, or bind it to the current password hash.",
        ))  # fmt: skip

    # --- In-memory protections -------------------------------------------------------------------------
    if "_pending" in read(BACKEND / "app/services/otp_service.py") and "In-memory" in read(config):
        findings.append(Finding(
            "SEC-MEMORY-LIMITS", "Rate limits and one-time codes are kept in process memory", "Low", "Abuse protection",
            line_of(config, r"In-memory"),
            "Sign-in throttling, request limits and pending email codes live in the backend process (config.py: 'In-memory sliding windows, per process').",
            "A restart clears them, and with several backend processes each keeps its own counters, multiplying the allowed attempts.",
            "Before running more than one process, move the counters and pending codes to a shared store such as Redis.",
        ))  # fmt: skip

    # --- Transport -------------------------------------------------------------------------------------
    if re.search(r"hsts_enabled:\s*bool\s*=\s*False", read(config)):
        findings.append(Finding(
            "SEC-HSTS-DEFAULT", "HSTS is off by default", "Low", "Transport security", line_of(config, r"hsts_enabled"),
            "hsts_enabled defaults to False (correct for local HTTP development).",
            "A production deployment that forgets HSTS_ENABLED=true lets a first visit be downgraded to HTTP.",
            "Set HSTS_ENABLED=true in the production environment and serve only over HTTPS.",
        ))  # fmt: skip

    # --- Secrets and configuration ---------------------------------------------------------------------
    if "_require_real_secret_outside_development" in read(config):
        controls.append(Control("Development JWT secret refused outside development",
                                "config.py rejects the built-in secret, or any secret shorter than 32 bytes, unless ENVIRONMENT is development/test."))  # fmt: skip
    env_text = read(BACKEND / ".env")
    secret = re.search(r"^JWT_SECRET_KEY=(.*)$", env_text, re.M)
    dev_secret = re.search(r'DEVELOPMENT_JWT_SECRET = "([^"]+)"', read(config))
    if env_text and dev_secret and (not secret or secret.group(1).strip() in ("", dev_secret.group(1))):
        findings.append(Finding(
            "SEC-LOCAL-SECRET", "This computer's backend/.env uses the development JWT secret", "Low", "Secrets",
            "backend/.env", "JWT_SECRET_KEY is empty or equal to the public development value (the value itself is not printed).",
            "Anyone who knows the public default could sign tokens for this local instance.",
            "Generate one: python -c \"import secrets; print(secrets.token_urlsafe(48))\" and set JWT_SECRET_KEY in backend/.env.",
        ))  # fmt: skip
    if "*" not in read(config) or "_reject_wildcard_cors" in read(config):
        controls.append(Control("CORS limited to listed origins", "config.py refuses '*' in CORS_ORIGINS; only the web and Expo origins are allowed."))

    # --- Other verified controls ----------------------------------------------------------------------
    if "argon2" in read(security).lower():
        controls.append(Control("Passwords hashed with Argon2", "app/core/security.py hashes passwords with argon2-cffi's PasswordHasher (Argon2id)."))
    if "Content-Security-Policy" in read(main) and "X-Frame-Options" in read(main):
        controls.append(Control("Security headers on every API response",
                                "main.py sets Content-Security-Policy, X-Frame-Options DENY, nosniff, Referrer-Policy no-referrer and CORP."))  # fmt: skip
    if "login_max_failures_per_account" in read(config):
        controls.append(Control("Brute-force protection on sign-in", "Failed sign-ins are limited per account and per IP (429 with Retry-After)."))
    if "MAX_ATTEMPTS" in read(BACKEND / "app/services/otp_service.py"):
        controls.append(Control("Email codes are short-lived and attempt-limited",
                                "otp_service.py keeps only an HMAC of each code; 10-minute expiry, 5 wrong guesses, 60 s resend delay."))  # fmt: skip
    if "max_image_size_mb" in read(config):
        controls.append(Control("Upload limits", "Image size, dimensions and pixel count are capped; only JPEG/PNG/WebP are accepted."))
    if "allowed_hosts" in read(BACKEND / "app/osint/base.py"):
        controls.append(Control("Outbound requests restricted (SSRF)", "OSINT connectors fetch only from each connector's allowed hosts through SafeFetcher."))
    migrations = "".join(read(path) for path in (BACKEND / "migrations/versions").glob("*.py"))
    if "audit_logs_no_delete" in migrations and "audit_logs_no_update" in migrations:
        controls.append(Control("Audit trail is append-only", "A migration adds database triggers that block UPDATE and DELETE on audit_logs."))
    return findings, controls
