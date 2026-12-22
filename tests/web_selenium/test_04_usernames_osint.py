"""Usernames & OSINT"""

import pytest

from e2e_common.api import add_username, create_investigation, set_status, unique
from helpers import SLOW, App, api_register


@pytest.fixture
def case(app: App, servers):  # noqa: ANN201
    account = api_register(servers, "osint")
    investigation = create_investigation(servers, account, unique("Osint"))
    app.sign_in(account.email, account.password)
    app.open_investigation(investigation["id"], "osint")
    return account, investigation


def test_add_a_username(app: App, case, step) -> None:
    """Add a username; it is stored in lower case and listed"""
    step("Type 'E2E_User.One' and click Add Username")
    app.fill("Username", "E2E_User.One")
    app.click("Add Username")
    app.see("Added @e2e_user.one")
    step("It appears in the list as 'Not searched yet'")
    listed = app.find("//ul[@aria-label='Added usernames']", "the username list")
    app.see("@e2e_user.one", scope=listed)
    app.see("Not searched yet", scope=listed)


def test_duplicate_and_invalid_usernames(app: App, case, step) -> None:
    """A duplicate username is flagged, and an invalid one is refused"""
    app.fill("Username", "dup_name")
    app.click("Add Username")
    app.see("Added @dup_name")
    step("Add the same username again (different case)")
    app.fill("Username", "DUP_NAME")
    app.click("Add Username")
    app.see("Username already added")
    step("Add a username with a space")
    app.fill("Username", "bad name")
    app.click("Add Username")
    app.see("Username not accepted")


def test_remove_a_username_with_confirmation(app: App, servers, case, step) -> None:
    """Remove asks for confirmation, then clears the username and its messages"""
    account, investigation = case
    add_username(servers, account, investigation["id"], "remove_me")
    app.open_investigation(investigation["id"], "osint")
    app.fill("Username", "added_now")
    app.click("Add Username")
    app.see("Added @added_now")
    step("Click Remove on @remove_me and confirm")
    app.click("Remove remove_me")
    app.see("@remove_me and its OSINT results", scope=app.dialog())
    app.confirm("Remove username")
    app.gone("@remove_me")
    step("The 'Added' message is cleared after a removal")
    assert not app.sees("Added @added_now", timeout=1)


def test_source_choice_and_run_button(app: App, case, step) -> None:
    """'Search on' lists the sources; Run is disabled with no usernames or no source ticked"""
    app.see("Search on")
    github = app.find("//fieldset[legend[normalize-space()='Search on']]//label[contains(., 'GitHub')]/input", "the GitHub source")
    assert github.is_selected(), "configured sources are ticked by default"
    step("With no usernames, Run OSINT Discovery is disabled")
    app.see("No usernames to search")
    assert not app.button("Run OSINT Discovery").is_enabled()
    step("Add a username; untick every source; Run stays disabled")
    app.fill("Username", "octocat")
    app.click("Add Username")
    app.see("Added @octocat")
    app.click_element(github)
    assert not app.button("Run OSINT Discovery").is_enabled()
    app.click_element(github)
    assert app.button("Run OSINT Discovery").is_enabled()


@pytest.mark.network
def test_run_osint_discovery(app: App, case, step) -> None:
    """Run OSINT discovery for 'octocat' on GitHub and see per-source results (needs internet)"""
    app.fill("Username", "octocat")
    app.click("Add Username")
    app.see("Added @octocat")
    step("Run OSINT Discovery")
    app.click("Run OSINT Discovery")
    finished = app.see("Discovery finished", timeout=SLOW)
    step(f"Run finished: {finished.text}")
    results = app.find("//ul[@aria-label='Source results per username']", "the per-source results", SLOW)
    app.see("@octocat", scope=results)
    if app.sees("Found on GitHub", timeout=3):
        step("GitHub found the account: its profile card is listed")
        app.find("//section[@aria-label='Discovered profiles']//article", "a discovered profile card")
        app.see("Exact username")
    else:
        step("GitHub did not answer (offline or rate-limited): the failure is reported per source")
        app.see("GitHub", scope=results)


def test_closed_investigation_cannot_run_discovery(app: App, servers, step) -> None:
    """A completed investigation explains that discovery needs it to be Active"""
    account = api_register(servers, "closed")
    investigation = create_investigation(servers, account, unique("Closed"))
    add_username(servers, account, investigation["id"], "someone")
    set_status(servers, account, investigation["id"], "COMPLETED")
    app.sign_in(account.email, account.password)
    app.open_investigation(investigation["id"], "osint")
    step("Open Usernames & OSINT on a Completed investigation")
    app.see("This investigation is completed.")
    app.see("Set its status to ACTIVE to run discovery.")
    assert not app.button("Run OSINT Discovery").is_enabled()
