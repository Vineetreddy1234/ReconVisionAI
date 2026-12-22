"""Signed-in account management: edit profile, change password, delete account."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cv.storage import get_image_storage
from app.models import Image, Investigation, User
from tests.conftest import API, DEFAULT_PASSWORD, AuthHeaders
from tests.image_fixtures import blank_image

ME = f"{API}/auth/me"
PASSWORD = f"{API}/auth/me/password"
LOGIN = f"{API}/auth/login"


# --- Edit profile ----------------------------------------------------------------------------------


def test_edit_names_updates_display_name(client: TestClient, user_a: AuthHeaders) -> None:
    response = client.patch(ME, json={"first_name": " Ada ", "last_name": "Lovelace"}, headers=user_a)
    assert response.status_code == 200
    body = response.json()
    assert (body["first_name"], body["last_name"], body["display_name"]) == ("Ada", "Lovelace", "Ada Lovelace")
    assert client.get(ME, headers=user_a).json()["display_name"] == "Ada Lovelace"


def test_edit_username_is_normalised_and_unique(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    assert client.patch(ME, json={"username": "Ada.L"}, headers=user_a).json()["username"] == "ada.l"
    taken = client.patch(ME, json={"username": "ADA.L"}, headers=user_b)
    assert taken.status_code == 409
    assert taken.json() == {"detail": "This username is already taken"}


def test_edit_keeps_omitted_fields_and_rejects_bad_input(client: TestClient, user_a: AuthHeaders) -> None:
    before = client.get(ME, headers=user_a).json()
    assert client.patch(ME, json={}, headers=user_a).json() == before
    for bad in [{"email": "new@example.com"}, {"username": "no spaces"}, {"first_name": "  "}, {"is_active": False}]:
        assert client.patch(ME, json=bad, headers=user_a).status_code == 422, bad


def test_account_endpoints_require_sign_in(client: TestClient) -> None:
    assert client.patch(ME, json={"first_name": "X"}).status_code == 401
    assert client.post(PASSWORD, json={"current_password": "a", "new_password": "NewPass123"}).status_code == 401
    assert client.request("DELETE", ME, json={"password": "a"}).status_code == 401


# --- Change password -------------------------------------------------------------------------------


def test_change_password(client: TestClient, user_a: AuthHeaders) -> None:
    response = client.post(PASSWORD, json={"current_password": DEFAULT_PASSWORD, "new_password": "NewPass123"}, headers=user_a)
    assert response.status_code == 200
    assert client.post(LOGIN, json={"email": "user.a@example.com", "password": "NewPass123"}).status_code == 200
    assert client.post(LOGIN, json={"email": "user.a@example.com", "password": DEFAULT_PASSWORD}).status_code == 401


def test_wrong_current_password_is_400_and_keeps_the_session(client: TestClient, user_a: AuthHeaders) -> None:
    response = client.post(PASSWORD, json={"current_password": "Wrong1234", "new_password": "NewPass123"}, headers=user_a)
    assert response.status_code == 400
    assert response.json() == {"detail": "Current password is incorrect"}
    assert client.get(ME, headers=user_a).status_code == 200


def test_new_password_must_be_strong_and_different(client: TestClient, user_a: AuthHeaders) -> None:
    same = client.post(PASSWORD, json={"current_password": DEFAULT_PASSWORD, "new_password": DEFAULT_PASSWORD}, headers=user_a)
    assert same.status_code == 400
    weak = client.post(PASSWORD, json={"current_password": DEFAULT_PASSWORD, "new_password": "short"}, headers=user_a)
    assert weak.status_code == 422


# --- Delete account --------------------------------------------------------------------------------


def test_delete_account_removes_its_investigations_and_files(
    client: TestClient, db: Session, user_a: AuthHeaders, user_b: AuthHeaders
) -> None:
    mine = client.post(f"{API}/investigations", json={"name": "Mine"}, headers=user_a).json()["id"]
    theirs = client.post(f"{API}/investigations", json={"name": "Theirs"}, headers=user_b).json()["id"]
    upload = client.post(
        f"{API}/investigations/{mine}/images", files={"file": ("a.png", blank_image(), "image/png")}, headers=user_a
    )
    assert upload.status_code == 201, upload.text
    stored = get_image_storage().path(db.scalars(select(Image.file_path)).one())
    assert stored.exists()

    assert client.request("DELETE", ME, json={"password": "Wrong1234"}, headers=user_a).status_code == 400
    assert client.get(ME, headers=user_a).status_code == 200  # still there

    assert client.request("DELETE", ME, json={"password": DEFAULT_PASSWORD}, headers=user_a).status_code == 204
    assert client.get(ME, headers=user_a).status_code == 401
    assert client.post(LOGIN, json={"email": "user.a@example.com", "password": DEFAULT_PASSWORD}).status_code == 401
    assert not stored.exists()
    assert db.scalar(select(func.count()).select_from(Image)) == 0
    assert list(db.scalars(select(Investigation.id))) == [theirs]  # other accounts untouched
    assert [u.email for u in db.scalars(select(User))] == ["user.b@example.com"]


def test_deleted_email_can_register_again(client: TestClient, user_a: AuthHeaders, register_and_login) -> None:
    client.request("DELETE", ME, json={"password": DEFAULT_PASSWORD}, headers=user_a)
    assert client.get(ME, headers=register_and_login("user.a@example.com")).status_code == 200


# --- Change email ----------------------------------------------------------------------------------

SEND_EMAIL_CODE = f"{API}/auth/me/email/send-code"
CONFIRM_EMAIL = f"{API}/auth/me/email"


def emailed_code(outbox) -> str:
    return next(word.rstrip(".") for word in outbox[-1][2].split() if word.rstrip(".").isdigit() and len(word.rstrip(".")) == 6)


def test_change_email_with_code_sent_to_the_new_address(client: TestClient, outbox, user_a: AuthHeaders) -> None:
    response = client.post(SEND_EMAIL_CODE, json={"new_email": "New.A@Example.com"}, headers=user_a)
    assert response.status_code == 202
    to, subject, _ = outbox[-1]
    assert to == "new.a@example.com" and subject == "Confirm your new ReconVision AI email"
    assert client.get(ME, headers=user_a).json()["email"] == "user.a@example.com"  # unchanged until confirmed

    confirmed = client.post(CONFIRM_EMAIL, json={"new_email": "new.a@example.com", "code": emailed_code(outbox)}, headers=user_a)
    assert confirmed.status_code == 200 and confirmed.json()["email"] == "new.a@example.com"
    assert client.get(ME, headers=user_a).status_code == 200  # the session survives the change
    assert client.post(LOGIN, json={"email": "new.a@example.com", "password": DEFAULT_PASSWORD}).status_code == 200
    assert client.post(LOGIN, json={"email": "user.a@example.com", "password": DEFAULT_PASSWORD}).status_code == 401


def test_change_email_checks(client: TestClient, outbox, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    def send(new_email: str):
        return client.post(SEND_EMAIL_CODE, json={"new_email": new_email}, headers=user_a)

    assert send("user.a@example.com").status_code == 400  # same address
    assert send("user.b@example.com").status_code == 409  # someone else's
    assert outbox == []


def test_email_change_code_is_bound_to_account_and_address(client: TestClient, outbox, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    client.post(SEND_EMAIL_CODE, json={"new_email": "new.a@example.com"}, headers=user_a)
    code = emailed_code(outbox)
    assert client.post(CONFIRM_EMAIL, json={"new_email": "new.a@example.com", "code": code}, headers=user_b).status_code == 400
    assert client.post(CONFIRM_EMAIL, json={"new_email": "other@example.com", "code": code}, headers=user_a).status_code == 400
    assert client.post(CONFIRM_EMAIL, json={"new_email": "new.a@example.com", "code": code}, headers=user_a).status_code == 200


# --- Username availability (checked while typing) ---------------------------------------------------

AVAILABLE = f"{API}/auth/username-available"


def test_username_availability(client: TestClient, user_a: AuthHeaders) -> None:
    client.patch(ME, json={"username": "ada.l"}, headers=user_a)
    assert client.get(AVAILABLE, params={"username": "free_name"}).json() == {"username": "free_name", "available": True}
    assert client.get(AVAILABLE, params={"username": "ADA.L"}).json() == {"username": "ada.l", "available": False}
    for bad in ["ab", "has space", "bad!char"]:
        assert client.get(AVAILABLE, params={"username": bad}).status_code == 422
