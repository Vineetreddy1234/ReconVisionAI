"""Profile & account"""

from e2e_common.api import PASSWORD, unique
from helpers import MobileApp, api_register


def test_profile_shows_the_account_details(signed_in: MobileApp, account, step) -> None:
    """The Profile tab shows the account's details"""
    app = signed_in
    step("Profile tab")
    app.tab("Profile")
    app.see("Account details")
    for value in (account.first_name, account.last_name, f"@{account.username}", account.email, "Active"):
        app.see(value)


def test_edit_details_with_live_username_check(app: MobileApp, servers, step) -> None:
    """Edit details: a taken username is flagged; saving a free one updates the profile"""
    account = api_register(servers, "mprofedit")
    other = api_register(servers, "mprofother")
    app.sign_in(account.email, account.password)
    app.tab("Profile")
    step("Edit")
    app.tap("Edit")
    step("Another account's username is flagged")
    app.fill("Username", other.username)
    app.see("This username is already taken. Choose another one.")
    step("Change the names, pick a free username, Save changes")
    new_username = unique("mrenamed")
    app.fill("First name", "Kavya")
    app.fill("Last name", "Nair")
    app.fill("Username", new_username)
    app.see("Username is available")
    app.tap("Save changes")
    app.see("Your details have been updated.")
    app.see(f"@{new_username}")


def test_change_email_with_a_code(app: MobileApp, servers, step) -> None:
    """Change email: code sent to the new address, then the email switches"""
    account = api_register(servers, "mprofemail")
    new_email = f"{unique('mnewmail')}@example.com"
    app.sign_in(account.email, account.password)
    app.tab("Profile")
    step("New email > Send code")
    app.fill("New email", new_email)
    app.tap("Send code")
    app.see("Check the new inbox")
    step("Enter the code sent to the new address")
    app.fill("Confirmation code", servers.email_code(new_email))
    app.tap("Confirm new email")
    app.see(f"Your email is now {new_email}.")


def test_change_password(app: MobileApp, servers, step) -> None:
    """Change password, then sign in with the new password"""
    account = api_register(servers, "mprofpass")
    new_password = "Rotated789"
    app.sign_in(account.email, account.password)
    app.tab("Profile")
    step("Current, new and confirm password > Change password")
    app.fill("Current password", PASSWORD)
    app.fill("New password", new_password)
    app.fill("Confirm new password", new_password)
    app.tap("Change password")
    app.see("Your password has been changed.")
    step("Sign in again with the new password")
    app.sign_in(account.email, new_password)


def test_delete_account(app: MobileApp, servers, step) -> None:
    """Delete account: asks for the password, then returns to sign-in"""
    account = api_register(servers, "mprofdelete")
    app.sign_in(account.email, account.password)
    app.tab("Profile")
    step("Delete account > enter password > Delete my account")
    app.tap("Delete account")
    app.see("This permanently deletes your account.")
    app.fill("Enter your password to confirm", account.password)
    app.tap("Delete my account")
    app.see("Sign in to your investigation workspace")
    step("Signing in again fails")
    app.fill("Email or username", account.email)
    app.fill("Password", account.password)
    app.tap("Sign in")
    app.see("Sign-in failed")
