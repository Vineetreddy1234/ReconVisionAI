"""Authentication"""

from e2e_common.api import PASSWORD, unique
from helpers import MobileApp, api_register


def test_sign_in_screen_loads(app: MobileApp, step) -> None:
    """Sign-in screen shows the brand, the fields and the links"""
    step("Open the app signed out")
    app.see("ReconVision AI")
    app.see("Sign in to your investigation workspace")
    app.field("Email or username")
    app.field("Password")
    app.see("Forgot password?")
    app.see("Don't have an account?")
    assert not app.enabled("Sign in"), "Sign in should stay disabled until both fields are filled"


def test_password_show_hide(app: MobileApp, step) -> None:
    """The eye button shows and hides the password"""
    app.fill("Password", "Secret123")
    step("Tap 'Show password', then 'Hide password'")
    app.tap("Show password")
    app.by_label("Hide password")
    app.tap("Hide password")
    app.by_label("Show password")


def test_sign_up_in_three_steps(app: MobileApp, servers, step) -> None:
    """Sign up: details, email code, then username and password; lands on Home"""
    taken = api_register(servers, "mtaken")
    name = unique("msignup")
    email = f"{name}@example.com"
    step("Open Sign up")
    app.open_route("/register")
    app.see("Step 1 of 3 · Your details")

    step("Step 1: first name, last name, email")
    app.fill("First name", "Ravi")
    app.fill("Last name", "Kumar")
    app.fill("Email", email)
    app.tap("Continue")

    step("Step 2: the emailed code")
    app.see("Step 2 of 3 · Verify your email")
    app.fill("Verification code", servers.email_code(email))
    app.tap("Verify email")

    step("Step 3: a taken username is flagged live, then a free one")
    app.see("Step 3 of 3 · Account credentials")
    app.fill("Username", taken.username)
    app.see("This username is already taken. Choose another one.")
    app.fill("Username", name)
    app.see("Username is available")
    app.fill("Password", PASSWORD)
    app.fill("Confirm password", PASSWORD)
    app.tap("Create account")

    step("Signed in on Home")
    app.see("Welcome back, Ravi")


def test_wrong_password_is_refused(app: MobileApp, servers, step) -> None:
    """A wrong password shows 'Sign-in failed'"""
    account = api_register(servers, "mwrong")
    app.fill("Email or username", account.email)
    app.fill("Password", "WrongPass999")
    step("Sign in with a wrong password")
    app.tap("Sign in")
    app.see("Sign-in failed")
    app.see("Incorrect email, username or password")


def test_sign_in_and_log_out(app: MobileApp, servers, step) -> None:
    """Sign in with the username, then Profile > Log out with confirmation"""
    account = api_register(servers, "mlogout")
    step("Sign in with the username")
    app.sign_in(account.username, account.password)
    app.see(f"Welcome back, {account.first_name}")
    step("Profile > Log out > Cancel keeps you signed in")
    app.tab("Profile")
    app.tap("Log out")
    app.see("Log out?")
    app.alert_button("Cancel")
    app.see("Account details")
    step("Log out > Log out")
    app.tap("Log out")
    app.alert_button("Log out")
    app.see("Sign in to your investigation workspace")


def test_forgot_password_unknown_email(app: MobileApp, step) -> None:
    """Forgot password: an email with no account is refused on step 1"""
    app.tap_text("Forgot password?", exact=True)
    app.see("Step 1 of 3 · Find your account")
    app.fill("Email", f"{unique('mnobody')}@example.com")
    step("Send a reset code to an unregistered email")
    app.tap("Send reset code")
    app.see("No account found with this email")


def test_forgot_password_in_three_steps(app: MobileApp, servers, step) -> None:
    """Forgot password: email, code, new password; then sign in with it"""
    account = api_register(servers, "mreset")
    new_password = "Changed456"
    app.open_route("/forgot-password")
    step("Step 1: send the code")
    app.fill("Email", account.email)
    app.tap("Send reset code")
    step("Step 2: verify the code (no password fields yet)")
    app.see("Step 2 of 3 · Verify it's you")
    assert not app.sees("Confirm new password", timeout=1)
    app.fill("Reset code", servers.email_code(account.email))
    app.tap("Verify code")
    step("Step 3: the new password")
    app.see("Step 3 of 3 · Choose a new password")
    app.fill("New password", new_password)
    app.fill("Confirm new password", new_password)
    app.tap("Reset password")
    step("Back on sign-in with a notice; sign in with the new password")
    app.see("Password reset. Sign in with your new password.")
    app.fill("Password", new_password)
    app.tap("Sign in")
    app.see("An overview of your investigations.")
