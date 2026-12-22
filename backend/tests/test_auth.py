from collections.abc import Callable
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, create_email_verification_token, verify_password
from app.models import User
from tests.conftest import API, DEFAULT_PASSWORD, AuthHeaders

REGISTER = f"{API}/auth/register"
LOGIN = f"{API}/auth/login"
ME = f"{API}/auth/me"


def register(client: TestClient, email: str = "student@example.com", password: str = "StrongPassword123!", **extra: object):
    account = {"first_name": "Ada", "last_name": "Lovelace", "username": "ada_l", "email": email, "password": password}
    # The token proves the email was verified; normalised like the server does.
    account["verification_token"] = create_email_verification_token(email.strip().lower())
    return client.post(REGISTER, json={**account, **extra})


def bearer(token: str) -> AuthHeaders:
    return {"Authorization": f"Bearer {token}"}


# --- Registration --------------------------------------------------------------------------------


def test_register_returns_safe_user(client: TestClient) -> None:
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "student@example.com"
    assert (body["first_name"], body["last_name"], body["username"]) == ("Ada", "Lovelace", "ada_l")
    assert body["display_name"] == "Ada Lovelace"
    assert body["is_active"] is True
    assert set(body) == {"id", "email", "display_name", "first_name", "last_name", "username", "is_active", "created_at"}
    assert "password" not in response.text.lower()


def test_register_normalizes_email_case(client: TestClient) -> None:
    assert register(client, email="Student@Example.COM").json()["email"] == "student@example.com"


def test_register_stores_only_a_hash(client: TestClient, db: Session) -> None:
    register(client, password="StrongPassword123!")
    stored = db.scalars(select(User)).one()
    assert stored.password_hash != "StrongPassword123!"
    assert stored.password_hash.startswith("$argon2id$")
    assert verify_password("StrongPassword123!", stored.password_hash)


def test_register_duplicate_email_conflicts(client: TestClient) -> None:
    register(client)
    response = register(client, email="STUDENT@example.com", username="someone_else")
    assert response.status_code == 409
    assert response.json() == {"detail": "An account with this email already exists"}


def test_register_normalizes_username_case(client: TestClient) -> None:
    assert register(client, username="  Ada.L-99 ").json()["username"] == "ada.l-99"


def test_register_duplicate_username_conflicts(client: TestClient) -> None:
    register(client, username="ada_l")
    response = register(client, email="other@example.com", username="ADA_L")
    assert response.status_code == 409
    assert response.json() == {"detail": "This username is already taken"}


@pytest.mark.parametrize("username", ["ab", "x" * 31, "has space", "bad!char", "", "   "])
def test_register_rejects_invalid_username(client: TestClient, username: str) -> None:
    assert register(client, username=username).status_code == 422


@pytest.mark.parametrize("field", ["first_name", "last_name", "username"])
def test_register_requires_names_and_username(client: TestClient, field: str) -> None:
    account = {"first_name": "Ada", "last_name": "Lovelace", "username": "ada_l", "email": "a@example.com", "password": "StrongPassword123!"}
    account["verification_token"] = create_email_verification_token("a@example.com")
    del account[field]
    assert client.post(REGISTER, json=account).status_code == 422
    assert client.post(REGISTER, json={**account, field: "   "}).status_code == 422


@pytest.mark.parametrize("email", ["not-an-email", "missing@tld", "", "a@b@c.com"])
def test_register_rejects_invalid_email(client: TestClient, email: str) -> None:
    assert register(client, email=email).status_code == 422


@pytest.mark.parametrize("password", ["short1", "onlyletters", "1234567890", "x" * 120 + "1" * 9])
def test_register_rejects_weak_or_invalid_password(client: TestClient, password: str) -> None:
    response = register(client, password=password)
    assert response.status_code == 422
    assert password not in response.text  # validation errors never echo the submitted password


def test_register_rejects_client_supplied_fields(client: TestClient) -> None:
    assert register(client, is_active=False).status_code == 422
    assert register(client, password_hash="x").status_code == 422
    assert register(client, display_name="x").status_code == 422  # derived from first + last name


# --- Login ---------------------------------------------------------------------------------------


def test_login_returns_bearer_token(client: TestClient) -> None:
    register(client)
    response = client.post(LOGIN, json={"email": "student@example.com", "password": "StrongPassword123!"})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == get_settings().access_token_expire_minutes * 60
    claims = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert claims["type"] == "access" and claims["exp"] > claims["iat"]


def test_login_wrong_password_and_unknown_account_look_identical(client: TestClient) -> None:
    register(client)
    wrong_password = client.post(LOGIN, json={"email": "student@example.com", "password": "WrongPassword1"})
    unknown_account = client.post(LOGIN, json={"email": "nobody@example.com", "password": "WrongPassword1"})
    assert wrong_password.status_code == unknown_account.status_code == 401
    assert wrong_password.json() == unknown_account.json() == {"detail": "Incorrect email, username or password"}
    assert wrong_password.headers["www-authenticate"] == "Bearer"


def test_login_with_username_or_email(client: TestClient) -> None:
    register(client)  # username "ada_l"
    for identifier in ("ada_l", "  ADA_L ", "Student@Example.com"):
        response = client.post(LOGIN, json={"identifier": identifier, "password": "StrongPassword123!"})
        assert response.status_code == 200, identifier
    # An unknown username fails exactly like a wrong password.
    unknown = client.post(LOGIN, json={"identifier": "nobody", "password": "StrongPassword123!"})
    wrong = client.post(LOGIN, json={"identifier": "ada_l", "password": "WrongPassword1"})
    assert unknown.status_code == wrong.status_code == 401 and unknown.json() == wrong.json()
    assert client.post(LOGIN, json={"identifier": "", "password": "x"}).status_code == 422
    assert client.post(LOGIN, json={"identifier": "ada_l", "email": "student@example.com", "password": "x"}).status_code == 422


def test_login_lockout_counts_email_and_username_together(client: TestClient) -> None:
    register(client)
    limit = get_settings().login_max_failures_per_account
    for i in range(limit):
        client.post(LOGIN, json={"identifier": "ada_l" if i % 2 else "student@example.com", "password": "WrongPassword1"})
    assert client.post(LOGIN, json={"identifier": "ada_l", "password": "StrongPassword123!"}).status_code == 429


def test_login_inactive_user_forbidden(client: TestClient, db: Session) -> None:
    register(client)
    db.scalars(select(User)).one().is_active = False
    db.commit()
    response = client.post(LOGIN, json={"email": "student@example.com", "password": "StrongPassword123!"})
    assert response.status_code == 403


# --- Current user --------------------------------------------------------------------------------


def test_me_with_valid_token(client: TestClient, user_a: AuthHeaders) -> None:
    response = client.get(ME, headers=user_a)
    assert response.status_code == 200
    assert response.json()["email"] == "user.a@example.com"
    assert "password" not in response.text.lower()


def test_me_missing_token(client: TestClient) -> None:
    response = client.get(ME)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("token", ["garbage", "a.b.c", ""])
def test_me_invalid_token(client: TestClient, token: str) -> None:
    assert client.get(ME, headers=bearer(token)).status_code == 401


def test_me_token_signed_with_other_key(client: TestClient, user_a: AuthHeaders) -> None:
    forged = jwt.encode({"sub": "1", "iat": 0, "exp": 9999999999, "type": "access"}, "x" * 32, algorithm="HS256")
    assert client.get(ME, headers=bearer(forged)).status_code == 401


def test_me_rejects_unsigned_token(client: TestClient, user_a: AuthHeaders) -> None:
    unsigned = jwt.encode({"sub": "1", "iat": 0, "exp": 9999999999, "type": "access"}, None, algorithm="none")
    assert client.get(ME, headers=bearer(unsigned)).status_code == 401


def test_me_expired_token(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    user_id = db.scalars(select(User.id)).one()
    expired = create_access_token(user_id, expires_delta=timedelta(seconds=-1))
    assert client.get(ME, headers=bearer(expired)).status_code == 401


def test_me_token_for_deleted_user(client: TestClient) -> None:
    assert client.get(ME, headers=bearer(create_access_token(424242))).status_code == 401


def test_me_inactive_user(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    db.scalars(select(User)).one().is_active = False
    db.commit()
    assert client.get(ME, headers=user_a).status_code == 403


def test_logout_is_client_side_only(client: TestClient, register_and_login: Callable[[str], AuthHeaders]) -> None:
    # Stateless JWTs: there is deliberately no server logout endpoint pretending to revoke tokens.
    register_and_login("someone@example.com")
    assert client.post(f"{API}/auth/logout").status_code in (404, 405)


def test_default_password_fixture_meets_policy(client: TestClient) -> None:
    assert register(client, password=DEFAULT_PASSWORD).status_code == 201
