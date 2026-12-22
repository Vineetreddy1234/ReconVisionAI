"""Investigations"""

from e2e_common.api import create_investigation, unique
from helpers import MobileApp, api_register


def test_create_an_investigation(signed_in: MobileApp, step) -> None:
    """Create an investigation from the Investigations tab; it opens on Overview"""
    app = signed_in
    name = unique("MCase")
    step("Investigations tab > New Investigation")
    app.tab("Investigations")
    app.tap("New Investigation")
    step("Fill name and description, then Create")
    app.fill("Name", name)
    app.fill("Description (optional)", "Created by the Appium suite.")
    app.tap("Create")
    step("The workspace opens")
    app.see(name)
    app.see("Created by the Appium suite.")
    app.by_label("Status: Draft")


def test_search_filters_the_list(app: MobileApp, servers, step) -> None:
    """Search narrows the list by name and explains when nothing matches"""
    account = api_register(servers, "msearch")
    keep = create_investigation(servers, account, unique("Phishing"))
    other = create_investigation(servers, account, unique("Vendor"))
    app.sign_in(account.email, account.password)
    app.tab("Investigations")
    step("Search for one name")
    search = app.by_label("Search investigations")
    search.send_keys(keep["name"])
    app.by_label(f"Open {keep['name']}")
    app.gone(other["name"])
    step("Search for something that does not exist")
    search.clear()
    search.send_keys("zz-no-such-case")
    app.see('No investigations match "zz-no-such-case".')


def test_edit_status_from_more_actions(app: MobileApp, servers, step) -> None:
    """More actions > Edit investigation changes the name and status"""
    account = api_register(servers, "medit")
    case = create_investigation(servers, account, unique("Before"))
    app.sign_in(account.email, account.password)
    app.open_route(f"/investigations/{case['id']}")
    renamed = unique("After")
    step("More actions > Edit investigation")
    app.tap("More actions")
    app.tap_text("Edit investigation", exact=True)
    app.see("Edit investigation")
    step("Rename, choose Active, Save")
    app.fill("Name", renamed)
    app.tap("Active")
    app.tap("Save")
    app.see(renamed)
    app.by_label("Status: Active")


def test_delete_with_confirmation(app: MobileApp, servers, step) -> None:
    """Delete from the list asks first; Cancel keeps it, confirming removes it"""
    account = api_register(servers, "mdelete")
    case = create_investigation(servers, account, unique("ToDelete"))
    app.sign_in(account.email, account.password)
    app.tab("Investigations")
    step("Tap delete, then Cancel")
    app.tap(f"Delete {case['name']}")
    app.see("Delete investigation?")
    app.tap("Cancel", last=True)
    app.by_label(f"Open {case['name']}")
    step("Tap delete again and confirm")
    app.tap(f"Delete {case['name']}")
    app.tap("Delete investigation")
    app.see("No investigations yet")


def test_workspace_sections(app: MobileApp, servers, step) -> None:
    """Every section tab of the workspace opens"""
    account = api_register(servers, "msections")
    case = create_investigation(servers, account, unique("Sections"))
    app.sign_in(account.email, account.password)
    app.open_route(f"/investigations/{case['id']}")
    expected = {
        "Usernames & OSINT": "OSINT Results",
        "Images & Faces": "Tap to choose an image",
        "Analysis": "Rebuild now",
        "Timeline": "Investigation Timeline",
        "Reports": "Existing reports",
        "Audit Log": "Not available on mobile yet",
        "Overview": "Where to go next",
    }
    for tab, shows in expected.items():
        step(f"Open the '{tab}' section")
        app.tap(tab)
        app.see(shows)
