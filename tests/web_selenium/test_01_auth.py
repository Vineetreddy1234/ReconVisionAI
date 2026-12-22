"""Authentication"""

from e2e_common.api import PASSWORD, unique
from helpers import App, api_register


def test_sign_in_page_loads(app: App, step) -> None:
    """Sign-in page shows the brand, the form and the links"""
    step("Open /login")
    assert app.heading() == "ReconVision AI"
    step("Check the form, 'Forgot password?' and 'Sign up'")
    app.field("Email or username")
    app.field("Password")
    app.see("Forgot password?")
    app.see("Don't have an account?")
    assert not app.button("Sign in").is_enabled(), "Sign in should stay disabled until both fields are filled"


def test_password_eye_toggle(app: App, step) -> None:
    """The eye button shows and hides the password"""
    password = app.fill("Password", "Secret123")
    assert password.get_attribute("type") == "password"
    step("Click 'Show password'")
    app.click("Show password")
    assert password.get_attribute("type") == "text"
    step("Click 'Hide password'")
    app.click("Hide password")
    assert password.get_attribute("type") == "password"


def test_sign_up_in_three_steps(app: App, servers, step) -> None:
    """Sign up: details, email code, then username and password; lands on the dashboard"""
    taken = api_register(servers, "taken")
    name = unique("signup")
    email = f"{name}@example.com"

    step("Open Sign up from the sign-in page")
    app.link("Sign up")
    app.wait_path("/register")
    app.see("Step 1 of 3 · Your details")

    step("Step 1: enter first name, last name and email")
    app.fill("First name", "Asha")
    app.fill("Last name", "Verma")
    app.fill("Email", email)
    app.click("Continue")

    step("Step 2: enter the 6-digit code emailed to the new address")
    app.see("Step 2 of 3 · Verify your email")
    app.see(f"We sent a 6-digit code to {email}")
    app.fill("Verification code", servers.email_code(email))
    app.click("Verify email")

    step("Step 3: a username that is already taken is flagged live")
    app.see("Step 3 of 3 · Account credentials")
    app.see("Email verified")
    app.fill("Username", taken.username)
    app.see("This username is already taken. Choose another one.")

    step("Step 3: choose a free username and a password")
    app.fill("Username", name)
    app.see("Username is available")
    app.fill("Password", PASSWORD)
    app.fill("Confirm password", PASSWORD)
    app.click("Create account")

    step("Signed in automatically on the dashboard")
    app.wait_path("/dashboard")
    app.see("Welcome back, Asha")


def test_sign_up_rejects_a_wrong_code(app: App, servers, step) -> None:
    """Sign up: a wrong email code is refused and the user stays on step 2"""
    email = f"{unique('wrongcode')}@example.com"
    app.go("/register")
    app.fill("First name", "Wrong")
    app.fill("Last name", "Code")
    app.fill("Email", email)
    app.click("Continue")
    real = servers.email_code(email)
    step("Enter a code that differs from the emailed one")
    app.fill("Verification code", "000000" if real != "000000" else "111111")
    app.click("Verify email")
    app.see("Verification failed")
    app.see("Step 2 of 3 · Verify your email")


def test_sign_up_rejects_an_existing_email(app: App, servers, step) -> None:
    """Sign up: an email that already has an account is refused on step 1"""
    existing = api_register(servers, "exists")
    app.go("/register")
    app.fill("First name", "Dup")
    app.fill("Last name", "Email")
    app.fill("Email", existing.email)
    step("Continue with a registered email")
    app.click("Continue")
    app.see("An account with this email already exists")
    app.see("Step 1 of 3 · Your details")


def test_sign_in_with_email_and_with_username(app: App, servers, step) -> None:
    """Sign in works with the email and with the username"""
    account = api_register(servers)
    step("Sign in with the email")
    app.sign_in(account.email, account.password)
    app.see(f"Welcome back, {account.first_name}")
    app.sign_out()
    step("Sign in with the username")
    app.sign_in(account.username, account.password)
    app.see(f"Welcome back, {account.first_name}")


def test_wrong_password_is_refused(app: App, servers, step) -> None:
    """A wrong password shows 'Sign-in failed' and stays on the sign-in page"""
    account = api_register(servers)
    app.fill("Email or username", account.email)
    app.fill("Password", "WrongPass999")
    step("Sign in with a wrong password")
    app.click("Sign in")
    app.see("Sign-in failed")
    app.see("Incorrect email, username or password")
    assert app.path == "/login"


def test_sign_out_from_the_account_menu(app: App, servers, step) -> None:
    """Log out from the account menu returns to sign-in, and the dashboard is protected again"""
    account = api_register(servers)
    app.sign_in(account.email, account.password)
    step("Account menu > Log out")
    app.sign_out()
    step("Open /dashboard again while signed out")
    app.go("/dashboard")
    app.wait_path("/login")


def test_forgot_password_rejects_an_unknown_email(app: App, step) -> None:
    """Forgot password: an email with no account is refused on step 1"""
    app.link("Forgot password?")
    app.wait_path("/forgot-password")
    app.fill("Email", f"{unique('nobody')}@example.com")
    step("Send a reset code to an unregistered email")
    app.click("Send reset code")
    app.see("No account found with this email")
    app.see("Step 1 of 3 · Find your account")


def test_forgot_password_in_three_steps(app: App, servers, step) -> None:
    """Forgot password: email, code, then a new password; sign in with the new password"""
    account = api_register(servers)
    new_password = "Changed456"
    app.go("/forgot-password")

    step("Step 1: send a reset code")
    app.fill("Email", account.email)
    app.click("Send reset code")

    step("Step 2: the password fields appear only after the code is verified")
    app.see("Step 2 of 3 · Verify it's you")
    assert not app.sees("Confirm new password", timeout=1)
    app.fill("Reset code", servers.email_code(account.email))
    app.click("Verify code")

    step("Step 3: choose the new password")
    app.see("Step 3 of 3 · Choose a new password")
    app.see("Code verified")
    app.fill("New password", new_password)
    app.fill("Confirm new password", new_password)
    app.click("Reset password")

    step("Back on sign-in with a success notice and the email filled in")
    app.wait_path("/login")
    app.see("Password reset. Sign in with your new password.")
    assert app.field("Email or username").get_attribute("value") == account.email

    step("Sign in with the new password")
    app.fill("Password", new_password)
    app.click("Sign in")
    app.wait_path("/dashboard")
