"""Access control & sessions"""

from e2e_common.api import create_investigation, unique
from helpers import App, api_register


def test_protected_pages_need_sign_in(app: App, step) -> None:
    """Signed out, every workspace page sends you to sign-in"""
    for path in ("/dashboard", "/investigations", "/investigations/1", "/profile"):
        step(f"Open {path} while signed out")
        app.go(path)
        app.wait_path("/login")


def test_signed_in_users_skip_the_auth_pages(signed_in: App, step) -> None:
    """Signed in, /login and /register go to the dashboard"""
    app = signed_in
    for path in ("/login", "/register", "/forgot-password"):
        step(f"Open {path} while signed in")
        app.go(path)
        app.wait_path("/dashboard")


def test_unknown_pages_go_to_the_dashboard(signed_in: App, step) -> None:
    """An unknown address goes to the dashboard"""
    signed_in.go("/no-such-page")
    signed_in.wait_path("/dashboard")


def test_other_peoples_investigations_are_not_found(app: App, servers, step) -> None:
    """Another account's investigation shows 'Investigation not found'"""
    owner = api_register(servers, "owner")
    secret = create_investigation(servers, owner, unique("Private"))
    intruder = api_register(servers, "intruder")
    step("Sign in as another account and open the owner's investigation address")
    app.sign_in(intruder.email, intruder.password)
    app.open_investigation(secret["id"])
    app.see("Investigation not found")
    assert not app.sees(secret["name"], timeout=1)


def test_an_invalid_session_returns_to_sign_in(signed_in: App, step) -> None:
    """A session the server rejects (expired or tampered token) returns to sign-in"""
    app = signed_in
    step("Replace the stored token with an invalid one, then load a page")
    app.driver.execute_script("window.localStorage.setItem('reconvision.accessToken', 'tampered.token.value');")
    app.go("/investigations")
    app.wait_path("/login")


def test_the_session_survives_a_reload(signed_in: App, step) -> None:
    """Reloading the page keeps you signed in"""
    app = signed_in
    step("Reload the dashboard")
    app.driver.refresh()
    app.see("Welcome back")
    assert app.path == "/dashboard"
