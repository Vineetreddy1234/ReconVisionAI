"""Home (dashboard)"""

from e2e_common.api import add_username, create_investigation, unique
from helpers import MobileApp, api_register


def test_new_account_sees_the_empty_home(app: MobileApp, servers, step) -> None:
    """A brand-new account sees 'Start your first investigation'"""
    account = api_register(servers, "mhomeempty")
    app.sign_in(account.email, account.password)
    app.see(f"Welcome back, {account.first_name}")
    app.see("Start your first investigation")
    step("'New Investigation' opens the create screen")
    app.tap("New Investigation")
    app.see("New investigation")
    app.field("Name")


def test_home_shows_totals_recent_and_status(app: MobileApp, servers, step) -> None:
    """Totals, recent investigations and 'By status' reflect the account's data"""
    account = api_register(servers, "mhomedata")
    first = create_investigation(servers, account, unique("Alpha"))
    add_username(servers, account, first["id"], "octocat")
    second = create_investigation(servers, account, unique("Bravo"))
    app.sign_in(account.email, account.password)
    step("Stat cards")
    for label in ("Investigations", "Usernames", "Profiles found", "Images"):
        app.see(label)
    step("Recent investigations and By status")
    app.see("Recent investigations")
    app.by_label(f"Open {first['name']}")
    app.see("By status")
    step("Open an investigation from the recent list")
    app.tap(f"Open {second['name']}")
    app.see(second["name"])
    app.by_label("Overview")
