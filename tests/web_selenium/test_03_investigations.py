"""Investigations"""

from e2e_common.api import create_investigation, unique
from helpers import App, api_register


def test_create_an_investigation(signed_in: App, step) -> None:
    """Create an investigation with a description; it opens on the Overview tab"""
    app = signed_in
    name = unique("Case")
    step("Investigations > New Investigation")
    app.link("Investigations")
    app.click("New Investigation")
    step("Fill the name and description, then Create")
    app.fill("Name", name)
    app.fill("Description (optional)", "Created by the Selenium suite.")
    app.click("Create")
    step("The new investigation opens")
    app.wait_path("/investigations/")
    assert app.heading() == name
    app.see("Created by the Selenium suite.")
    app.see("Draft")


def test_create_is_disabled_without_a_name(signed_in: App, step) -> None:
    """'Create' stays disabled until a name is entered, and Cancel closes the form"""
    app = signed_in
    app.go("/investigations?new=1")
    assert not app.button("Create").is_enabled()
    step("Cancel closes the form")
    app.click("Cancel")
    app.button("New Investigation")


def test_search_filters_the_list(app: App, servers, step) -> None:
    """Search narrows the list by name and explains when nothing matches"""
    account = api_register(servers, "search")
    keep = create_investigation(servers, account, unique("Phishing"))
    other = create_investigation(servers, account, unique("Vendor"))
    app.sign_in(account.email, account.password)
    app.go("/investigations")
    search = app.find("//input[@type='search']", "the search box")
    step("Search for one investigation's name")
    search.send_keys(keep["name"])
    app.see(keep["name"])
    app.gone(other["name"])
    step("Search for something that does not exist")
    search.clear()
    search.send_keys("zz-no-such-case")
    app.see('No investigations match "zz-no-such-case".')


def test_edit_name_description_and_status(app: App, servers, step) -> None:
    """Edit changes the name, description and status"""
    account = api_register(servers, "edit")
    case = create_investigation(servers, account, unique("Before"))
    app.sign_in(account.email, account.password)
    app.open_investigation(case["id"])
    renamed = unique("After")
    step("Edit > change name, description and status to Active > Save")
    app.click("Edit")
    form = app.card("Edit investigation")
    app.fill("Name", renamed, scope=form)
    app.fill("Description", "Updated description.", scope=form)
    app.select("Status", "Active", scope=form)
    app.click("Save", scope=form)
    step("The header and Overview show the changes")
    app.gone("Edit investigation")
    assert app.heading() == renamed
    app.see("Updated description.")
    app.see("Active")


def test_delete_from_the_list_with_confirmation(app: App, servers, step) -> None:
    """Delete from the list asks first; Cancel keeps it, confirming removes it"""
    account = api_register(servers, "dellist")
    case = create_investigation(servers, account, unique("ToDelete"))
    app.sign_in(account.email, account.password)
    app.go("/investigations")
    step("Click the delete icon, then Cancel")
    app.click(f"Delete {case['name']}")
    app.see("Delete investigation?", scope=app.dialog())
    app.click("Cancel", scope=app.dialog())
    app.see(case["name"])
    step("Click the delete icon again and confirm")
    app.click(f"Delete {case['name']}")
    app.confirm("Delete investigation")
    app.gone(case["name"])
    app.see("No investigations yet")


def test_delete_from_the_detail_page(app: App, servers, step) -> None:
    """Delete on the investigation page returns to the list"""
    account = api_register(servers, "deldetail")
    case = create_investigation(servers, account, unique("Gone"))
    app.sign_in(account.email, account.password)
    app.open_investigation(case["id"])
    step("Delete > Delete investigation")
    app.click("Delete")
    app.confirm("Delete investigation")
    app.wait_path("/investigations")
    app.gone(case["name"])


def test_overview_cards_and_next_steps(app: App, servers, step) -> None:
    """Overview shows Description, 'Where to go next' and Details, and next steps open their tabs"""
    account = api_register(servers, "overview")
    case = create_investigation(servers, account, unique("Overview"))
    app.sign_in(account.email, account.password)
    app.open_investigation(case["id"])
    for title in ("Description", "Where to go next", "Details"):
        app.card(title)
    app.see("No description.")
    step("'Where to go next' > Images & Face Detection")
    app.click("Images & Face Detection", scope=app.card("Where to go next"), exact=False)
    app.card("Images")
    assert "tab=images" in app.driver.current_url
