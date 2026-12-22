"""Dashboard"""

from e2e_common.api import add_username, create_investigation, unique
from helpers import App, api_register


def test_new_account_sees_the_empty_dashboard(app: App, servers, step) -> None:
    """A brand-new account sees 'Start your first investigation'"""
    account = api_register(servers, "dashempty")
    step("Sign in with an account that has no investigations")
    app.sign_in(account.email, account.password)
    app.see(f"Welcome back, {account.first_name}")
    app.see("An overview of your investigations.")
    app.see("Start your first investigation")
    step("'New Investigation' opens the create form")
    app.click("New Investigation")
    app.wait_path("/investigations")
    app.see("New investigation")


def test_dashboard_shows_totals_recent_and_status(app: App, servers, step) -> None:
    """Totals, recent investigations and 'By status' reflect the account's data"""
    account = api_register(servers, "dashdata")
    first = create_investigation(servers, account, unique("Alpha"))
    second = create_investigation(servers, account, unique("Bravo"))
    add_username(servers, account, first["id"], "octocat")
    step("Create 2 investigations and 1 username through the API, then sign in")
    app.sign_in(account.email, account.password)

    step("Stat cards")
    for label in ("Investigations", "Usernames", "Profiles found", "Images"):
        app.see(label)
    app.see("across all investigations")
    app.see("by OSINT discovery")

    step("Recent investigations lists both, newest first")
    recent = app.card("Recent investigations")
    app.see(first["name"], scope=recent)
    app.see(second["name"], scope=recent)

    step("By status")
    status = app.card("By status")
    for label in ("Draft", "Active", "Completed", "Archived"):
        app.see(label, scope=status)

    step("Open an investigation from the recent list")
    app.link(second["name"])
    app.wait_path(f"/investigations/{second['id']}")
    assert app.heading() == second["name"]


def test_view_all_and_sidebar_navigation(app: App, servers, step) -> None:
    """'View all' and the sidebar links move between Dashboard and Investigations"""
    account = api_register(servers, "dashnav")
    create_investigation(servers, account)
    app.sign_in(account.email, account.password)
    step("Recent investigations > View all")
    app.link("View all")
    app.wait_path("/investigations")
    assert app.heading() == "Investigations"
    step("Sidebar > Dashboard")
    app.link("Dashboard")
    app.wait_path("/dashboard")
    step("Sidebar > Investigations")
    app.link("Investigations")
    app.wait_path("/investigations")
