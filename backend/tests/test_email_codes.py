"""One-time email codes: sign-up verification and password reset (SMTP is captured, never used)."""

import re
import smtplib

import pytest
from fastapi.testclient import TestClient

from app.core import mailer
from app.core.email_templates import LOGO_CID, PASSWORD_RESET, SIGNUP, render_code_email
from app.core.config import get_settings
from app.core.security import create_access_token, create_email_verification_token
from app.services import auth_service, otp_service
from app.services.errors import ServiceUnavailableError
from app.services.otp_service import OtpPurpose
from tests.conftest import API, DEFAULT_PASSWORD, Outbox

SEND_CODE = f"{API}/auth/register/send-code"
VERIFY_CODE = f"{API}/auth/register/verify-code"
REGISTER = f"{API}/auth/register"
FORGOT = f"{API}/auth/password/forgot"
VERIFY_RESET = f"{API}/auth/password/verify-code"
RESET = f"{API}/auth/password/reset"
LOGIN = f"{API}/auth/login"
EMAIL = "new.user@example.com"


def code_in(outbox: Outbox) -> str:
    to, subject, body = outbox[-1]
    match = re.search(r"\b(\d{6})\b", body)
    assert match
    return match.group(1)


def account(token: str, email: str = EMAIL, **extra: str) -> dict[str, str]:
    base = {"first_name": "New", "last_name": "User", "username": "new_user", "email": email, "password": DEFAULT_PASSWORD}
    return {**base, "verification_token": token, **extra}


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


# --- Sign-up ---------------------------------------------------------------------------------------


def test_signup_with_emailed_code(client: TestClient, outbox: Outbox) -> None:
    response = client.post(SEND_CODE, json={"email": "New.User@Example.com"})
    assert response.status_code == 202
    assert response.json() == {"detail": "A verification code has been sent to your email", "expires_in": 600, "resend_after": 60}
    assert outbox[-1][0] == EMAIL  # normalised before sending

    verified = client.post(VERIFY_CODE, json={"email": EMAIL, "code": code_in(outbox)})
    assert verified.status_code == 200
    created = client.post(REGISTER, json=account(verified.json()["verification_token"]))
    assert created.status_code == 201
    assert client.post(LOGIN, json={"email": EMAIL, "password": DEFAULT_PASSWORD}).status_code == 200


def test_signup_code_is_single_use(client: TestClient, outbox: Outbox) -> None:
    client.post(SEND_CODE, json={"email": EMAIL})
    code = code_in(outbox)
    assert client.post(VERIFY_CODE, json={"email": EMAIL, "code": code}).status_code == 200
    again = client.post(VERIFY_CODE, json={"email": EMAIL, "code": code})
    assert again.status_code == 400
    assert again.json() == {"detail": "Invalid or expired code"}


def test_send_code_for_registered_email_conflicts_without_sending(client: TestClient, outbox: Outbox, user_a: dict) -> None:
    response = client.post(SEND_CODE, json={"email": "user.a@example.com"})
    assert response.status_code == 409
    assert outbox == []


def test_resend_is_rate_limited(client: TestClient, outbox: Outbox) -> None:
    assert client.post(SEND_CODE, json={"email": EMAIL}).status_code == 202
    response = client.post(SEND_CODE, json={"email": EMAIL})
    assert response.status_code == 429
    assert "seconds before requesting another code" in response.json()["detail"]
    assert len(outbox) == 1


def test_wrong_guesses_burn_the_code(client: TestClient, outbox: Outbox) -> None:
    client.post(SEND_CODE, json={"email": EMAIL})
    code = code_in(outbox)
    for _ in range(otp_service.MAX_ATTEMPTS):
        assert client.post(VERIFY_CODE, json={"email": EMAIL, "code": wrong(code)}).status_code == 400
    assert client.post(VERIFY_CODE, json={"email": EMAIL, "code": code}).status_code == 400


def test_code_is_bound_to_its_email_and_purpose(client: TestClient, outbox: Outbox) -> None:
    client.post(SEND_CODE, json={"email": EMAIL})
    code = code_in(outbox)
    assert client.post(VERIFY_CODE, json={"email": "other@example.com", "code": code}).status_code == 400
    assert not otp_service.verify_code(OtpPurpose.PASSWORD_RESET, EMAIL, code)
    assert client.post(VERIFY_CODE, json={"email": EMAIL, "code": code}).status_code == 200


def test_code_expires() -> None:
    code = otp_service.issue_code(OtpPurpose.REGISTER, EMAIL, now=0)
    assert not otp_service.verify_code(OtpPurpose.REGISTER, EMAIL, code, now=otp_service.CODE_TTL_SECONDS + 1)


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", ""])
def test_verify_rejects_malformed_codes(client: TestClient, code: str) -> None:
    assert client.post(VERIFY_CODE, json={"email": EMAIL, "code": code}).status_code == 422


def test_register_requires_a_matching_verification_token(client: TestClient) -> None:
    for token in ["not-a-token", create_email_verification_token("other@example.com"), create_access_token(1)]:
        response = client.post(REGISTER, json=account(token))
        assert response.status_code == 400
        assert "Verify your email address" in response.json()["detail"]
    assert client.post(REGISTER, json={k: v for k, v in account("x").items() if k != "verification_token"}).status_code == 422


def test_verification_token_is_not_an_access_token(client: TestClient) -> None:
    token = create_email_verification_token(EMAIL)
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_undelivered_code_can_be_requested_again_at_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object, **__: object) -> None:
        raise ServiceUnavailableError("Could not send the email. Please try again later.")

    monkeypatch.setattr(auth_service, "send_email", fail)
    assert client.post(SEND_CODE, json={"email": EMAIL}).status_code == 503
    assert client.post(SEND_CODE, json={"email": EMAIL}).status_code == 503  # not 429: the failed code was dropped


# --- Forgot / reset password -------------------------------------------------------------------------


def test_forgot_password_rejects_unknown_emails(client: TestClient, outbox: Outbox, user_a: dict) -> None:
    response = client.post(FORGOT, json={"email": "nobody@example.com"})
    assert response.status_code == 404
    assert response.json() == {"detail": "No account found with this email"}
    assert outbox == []
    assert client.post(FORGOT, json={"email": "user.a@example.com"}).status_code == 202
    assert [to for to, _, _ in outbox] == ["user.a@example.com"]


def verified_reset_token(client: TestClient, outbox: Outbox, email: str = "user.a@example.com") -> str:
    client.post(FORGOT, json={"email": email})
    response = client.post(VERIFY_RESET, json={"email": email, "code": code_in(outbox)})
    assert response.status_code == 200, response.text
    return response.json()["verification_token"]


def test_reset_password_in_three_steps(client: TestClient, outbox: Outbox, user_a: dict) -> None:
    email = "user.a@example.com"
    client.post(FORGOT, json={"email": email})
    code = code_in(outbox)
    assert "reset your password" in outbox[-1][2]

    assert client.post(VERIFY_RESET, json={"email": email, "code": wrong(code)}).status_code == 400
    token = client.post(VERIFY_RESET, json={"email": email, "code": code}).json()["verification_token"]
    assert client.post(VERIFY_RESET, json={"email": email, "code": code}).status_code == 400  # the code is used up

    assert client.post(RESET, json={"email": email, "reset_token": "forged", "new_password": "BrandNew123"}).status_code == 400
    assert client.post(RESET, json={"email": "user.b@example.com", "reset_token": token, "new_password": "BrandNew123"}).status_code == 400
    response = client.post(RESET, json={"email": email, "reset_token": token, "new_password": "BrandNew123"})
    assert response.status_code == 200
    assert client.post(LOGIN, json={"email": email, "password": "BrandNew123"}).status_code == 200
    assert client.post(LOGIN, json={"email": email, "password": DEFAULT_PASSWORD}).status_code == 401


def test_a_signup_token_cannot_reset_a_password(client: TestClient, outbox: Outbox, user_a: dict) -> None:
    from app.core.security import create_email_verification_token

    token = create_email_verification_token("user.a@example.com")  # sign-up proof, not a reset token
    response = client.post(RESET, json={"email": "user.a@example.com", "reset_token": token, "new_password": "BrandNew123"})
    assert response.status_code == 400


def test_reset_password_enforces_password_rules(client: TestClient, outbox: Outbox, user_a: dict) -> None:
    token = verified_reset_token(client, outbox)
    response = client.post(RESET, json={"email": "user.a@example.com", "reset_token": token, "new_password": "short"})
    assert response.status_code == 422


def test_forgot_password_asked_again_too_soon(client: TestClient, outbox: Outbox, user_a: dict) -> None:
    assert client.post(FORGOT, json={"email": "user.a@example.com"}).status_code == 202
    assert client.post(FORGOT, json={"email": "user.a@example.com"}).status_code == 429
    assert len(outbox) == 1


# --- SMTP mailer -----------------------------------------------------------------------------------


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self.calls: list[str] = [f"connect {host}:{port}"]
        self.sent: list[object] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *_: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: object) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login {user}")

    def send_message(self, message: object) -> None:
        self.sent.append(message)


@pytest.fixture
def smtp_settings(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    for name, value in {
        "smtp_host": "smtp.example.com",
        "smtp_username": "bot@example.com",
        "smtp_password": "app-password",
        "smtp_from": "",  # independent of the SMTP_FROM in backend/.env
        "smtp_security": "starttls",
    }.items():
        monkeypatch.setattr(settings, name, value)
    FakeSMTP.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    return settings


def test_mailer_sends_over_starttls_with_login(smtp_settings: object) -> None:
    mailer.send_email("to@example.com", "Subject", "Body 123456")
    (server,) = FakeSMTP.instances
    assert server.calls == ["connect smtp.example.com:587", "starttls", "login bot@example.com", "quit"]
    (message,) = server.sent
    assert message["From"] == "bot@example.com" and message["To"] == "to@example.com"


def test_mailer_turns_smtp_failures_into_503(smtp_settings: object, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(self: FakeSMTP, message: object) -> None:
        raise smtplib.SMTPRecipientsRefused({})

    monkeypatch.setattr(FakeSMTP, "send_message", refuse)
    with pytest.raises(ServiceUnavailableError):
        mailer.send_email("to@example.com", "Subject", "Body")


def test_mailer_requires_smtp_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "environment", "production")
    with pytest.raises(ServiceUnavailableError):
        mailer.send_email("to@example.com", "Subject", "Body")


# --- Email template ---------------------------------------------------------------------------------


def test_code_email_html_matches_purpose_and_escapes_the_name() -> None:
    signup = render_code_email(SIGNUP, "123456", 10, "<b>Ada</b>")
    assert "Verify Your Email" in signup.html and "123456" in signup.html and "Valid for 10 minutes" in signup.html
    assert "Hello &lt;b&gt;Ada&lt;/b&gt;," in signup.html and "<b>Ada</b>" not in signup.html
    assert f'src="cid:{LOGO_CID}"' in signup.html
    assert signup.subject == "Verify your email address for ReconVision AI"
    assert "Welcome to ReconVision AI" in signup.html
    assert "123456" in signup.text and "<strong" not in signup.text

    reset = render_code_email(PASSWORD_RESET, "654321", 10, None)
    assert "Reset Your Password" in reset.html and "account recovery" in reset.html
    assert reset.subject == "Reset your ReconVision AI password" and "654321" not in reset.subject
    assert "Hello," in reset.html and "Your password will not change." in reset.html


def test_signup_email_greets_by_first_name(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(auth_service, "send_email", lambda *args, **kwargs: calls.append({"args": args, **kwargs}))
    client.post(SEND_CODE, json={"email": EMAIL, "first_name": "Daman"})
    (call,) = calls
    assert "Hello Daman," in call["html"] and set(call["images"]) == {LOGO_CID}


def test_reset_email_greets_the_account_holder(client: TestClient, monkeypatch: pytest.MonkeyPatch, user_a: dict) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(auth_service, "send_email", lambda *args, **kwargs: calls.append({"args": args, **kwargs}))
    client.post(FORGOT, json={"email": "user.a@example.com"})
    assert "Hello Test," in calls[0]["html"]


def test_mailer_sends_html_with_the_logo_inside(smtp_settings: object) -> None:
    mail = render_code_email(SIGNUP, "123456", 10, "Ada")
    mailer.send_email("to@example.com", mail.subject, mail.text, html=mail.html, images={LOGO_CID: b"PNG-bytes"})
    (message,) = FakeSMTP.instances[0].sent
    assert message.get_content_type() == "multipart/alternative"
    text_part, html_part = message.get_payload()
    assert text_part.get_content_type() == "text/plain"
    assert html_part.get_content_type() == "multipart/related"
    html, logo = html_part.get_payload()
    assert "123456" in html.get_content()
    assert logo.get_content_type() == "image/png" and logo["Content-ID"] == f"<{LOGO_CID}>"
