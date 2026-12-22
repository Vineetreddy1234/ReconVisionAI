"""Profile & account"""

from e2e_common.api import PASSWORD, unique
from helpers import App, api_register


def test_profile_shows_the_account_details(signed_in: App, account, step) -> None:
    """Account menu > Profile shows the account's details"""
    app = signed_in
    step("Account menu > Profile")
    app.click("Account menu")
    app.click("Profile")
    app.wait_path("/profile")
    assert app.heading() == "Profile"
    details = app.card("Account details")
    for value in (account.first_name, account.last_name, f"@{account.username}", account.email, "Active"):
        app.see(value, scope=details)


def test_edit_details_with_live_username_check(app: App, servers, step) -> None:
    """Edit details: a taken username is flagged live; saving a free one updates the profile"""
    account = api_register(servers, "profedit")
    other = api_register(servers, "profother")
    app.sign_in(account.email, account.password)
    app.go("/profile")
    details = app.card("Account details")
    app.click("Edit", scope=details)
    step("Own username is not flagged as taken")
    assert not app.sees("This username is already taken", timeout=2)
    step("Another account's username is flagged")
    app.fill("Username", other.username, scope=details)
    app.see("This username is already taken. Choose another one.")
    assert not app.button("Save changes", scope=details).is_enabled()
    step("Change names and pick a free username, then save")
    new_username = unique("renamed")
    app.fill("First name", "Meera", scope=details)
    app.fill("Last name", "Iyer", scope=details)
    app.fill("Username", new_username, scope=details)
    app.see("Username is available")
    app.click("Save changes", scope=details)
    app.see("Your details have been updated.")
    app.see(f"@{new_username}", scope=details)
    app.see("Meera", scope=details)


def test_change_email_with_a_code(app: App, servers, step) -> None:
    """Change email: code sent to the new address, then the email switches (no password asked)"""
    account = api_register(servers, "profemail")
    new_email = f"{unique('newmail')}@example.com"
    app.sign_in(account.email, account.password)
    app.go("/profile")
    card = app.card("Change email")
    step("Enter a new email and send the code")
    assert "Current password" not in card.text, "changing email no longer asks for the password"
    app.fill("New email", new_email, scope=card)
    app.click("Send code", scope=card)
    app.see("Check the new inbox")
    step("Enter the code sent to the new address")
    app.fill("Confirmation code", servers.email_code(new_email), scope=card)
    app.click("Confirm new email", scope=card)
    app.see(f"Your email is now {new_email}.")
    step("Sign in with the new email")
    app.sign_out()
    app.sign_in(new_email, account.password)


def test_change_password(app: App, servers, step) -> None:
    """Change password: the old password stops working and the new one works"""
    account = api_register(servers, "profpass")
    new_password = "Rotated789"
    app.sign_in(account.email, account.password)
    app.go("/profile")
    card = app.card("Change password")
    step("Enter the current and the new password")
    app.fill("Current password", account.password, scope=card)
    app.fill("New password", new_password, scope=card)
    app.fill("Confirm new password", new_password, scope=card)
    app.click("Change password", scope=card)
    app.see("Your password has been changed.")
    step("The old password is refused, the new one works")
    app.sign_out()
    app.fill("Email or username", account.email)
    app.fill("Password", PASSWORD)
    app.click("Sign in")
    app.see("Sign-in failed")
    app.sign_in(account.email, new_password)


def test_change_password_rejects_a_wrong_current_password(app: App, servers, step) -> None:
    """Change password refuses a wrong current password"""
    account = api_register(servers, "profwrong")
    app.sign_in(account.email, account.password)
    app.go("/profile")
    card = app.card("Change password")
    app.fill("Current password", "NotMyPass1", scope=card)
    app.fill("New password", "Another123", scope=card)
    app.fill("Confirm new password", "Another123", scope=card)
    step("Submit with a wrong current password")
    app.click("Change password", scope=card)
    app.see("Could not change your password")
    app.see("Current password is incorrect")


def test_delete_account(app: App, servers, step) -> None:
    """Delete account: asks for the password, then signs out and the account no longer exists"""
    account = api_register(servers, "profdelete")
    app.sign_in(account.email, account.password)
    app.go("/profile")
    card = app.card("Delete account")
    step("Delete account > Cancel keeps it")
    app.click("Delete account", scope=card)
    app.see("This permanently deletes your account.")
    app.click("Cancel", scope=card)
    step("Delete account > enter password > Delete my account")
    app.click("Delete account", scope=card)
    app.fill("Enter your password to confirm", account.password, scope=card)
    app.click("Delete my account", scope=card)
    app.wait_path("/login")
    step("Signing in again fails")
    app.fill("Email or username", account.email)
    app.fill("Password", account.password)
    app.click("Sign in")
    app.see("Sign-in failed")
