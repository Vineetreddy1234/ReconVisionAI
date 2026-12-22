"""Usernames, OSINT, Images, Analysis, Timeline & Reports"""

import pytest

from e2e_common.api import add_username, create_investigation, unique
from helpers import SLOW, MobileApp, api_register


@pytest.fixture
def case(app: MobileApp, servers):  # noqa: ANN201
    account = api_register(servers, "mwork")
    investigation = create_investigation(servers, account, unique("Workspace"))
    app.sign_in(account.email, account.password)
    return account, investigation


def test_add_duplicate_and_remove_usernames(app: MobileApp, case, step) -> None:
    """Add a username, see a duplicate flagged, and remove it with confirmation"""
    _, investigation = case
    app.open_route(f"/investigations/{investigation['id']}/osint")
    step("Add 'Mobile_User'")
    app.fill("Username", "Mobile_User")
    app.tap("Add Username")
    app.see("Added @mobile_user")
    step("Add it again")
    app.fill("Username", "mobile_user")
    app.tap("Add Username")
    app.see("Username already added")
    step("Remove it and confirm")
    app.tap("Remove mobile_user")
    app.see("Remove username?")
    app.tap("Remove username")
    app.see("No usernames added yet.")


def test_source_checkboxes(app: MobileApp, servers, case, step) -> None:
    """'Search on' lists GitHub, ticked by default; unticking it disables Run"""
    account, investigation = case
    add_username(servers, account, investigation["id"], "octocat")
    app.open_route(f"/investigations/{investigation['id']}/osint")
    app.see("Search on")
    assert app.checked("GitHub"), "configured sources are ticked by default"
    step("Untick GitHub: Run OSINT Discovery is disabled")
    app.tap("GitHub")
    assert not app.enabled("Run OSINT Discovery")
    app.tap("GitHub")
    assert app.enabled("Run OSINT Discovery")


@pytest.mark.network
def test_run_osint_discovery(app: MobileApp, servers, case, step) -> None:
    """Run OSINT discovery for 'octocat' (needs internet)"""
    account, investigation = case
    add_username(servers, account, investigation["id"], "octocat")
    app.open_route(f"/investigations/{investigation['id']}/osint")
    step("Run OSINT Discovery")
    app.tap("Run OSINT Discovery")
    app.see("Discovery finished", timeout=SLOW)
    app.by_label("Source results per username")


def test_upload_an_image(app: MobileApp, case, pattern_image, step) -> None:
    """Upload a picture through the photo picker, then delete it"""
    _, investigation = case
    name = f"e2e-{unique('img')}.png"
    step("Copy a synthetic picture to the device's Pictures folder")
    app.push_image(pattern_image, name)
    app.open_route(f"/investigations/{investigation['id']}/images")
    step("Tap 'Upload an image' and pick the picture in the system photo picker")
    app.tap("Upload an image")
    if not app.sees(name, timeout=8) and not app.sees("Photos", timeout=2):
        pytest.skip("the system photo picker on this device was not recognised; upload is covered by the web suite")
    pick = app.driver.find_elements("-android uiautomator", 'new UiSelector().className("android.widget.ImageView").clickable(true)')
    if not pick:
        pytest.skip("no selectable picture in the photo picker")
    pick[0].click()
    app.see("Uploaded", timeout=SLOW)
    step("Delete the image and confirm")
    app.tap_text("Delete", exact=False)
    app.tap("Delete image")
    app.see("No images uploaded yet.")


def test_evidence_correlations_and_graph(app: MobileApp, servers, case, step) -> None:
    """Analysis: Rebuild now, then the Correlations and Graph views"""
    account, investigation = case
    add_username(servers, account, investigation["id"], "alpha_one")
    app.open_route(f"/investigations/{investigation['id']}/analysis")
    step("Rebuild now")
    app.tap("Rebuild now")
    app.see("Processing finished.", timeout=SLOW)
    step("Correlations view")
    app.tap("Correlations")
    app.by_label("Correlation type: All types")
    step("Graph view")
    app.tap("Graph")
    app.see("Investigation Graph")


def test_timeline_sync(app: MobileApp, servers, case, step) -> None:
    """Timeline: Sync Timeline records events"""
    account, investigation = case
    add_username(servers, account, investigation["id"], "timeline_user")
    app.open_route(f"/investigations/{investigation['id']}/timeline")
    step("Sync Timeline")
    app.tap("Sync Timeline")
    app.see("Timeline synchronized.", timeout=SLOW)
    app.tap("Timeline category: Discovery")
    app.tap("Timeline category: All")


def test_generate_and_delete_a_report(app: MobileApp, servers, case, step) -> None:
    """Reports: generate a PDF report, see it listed, delete it"""
    account, investigation = case
    add_username(servers, account, investigation["id"], "report_user")
    app.open_route(f"/investigations/{investigation['id']}/reports")
    step("Generate PDF Report")
    app.tap("Generate PDF Report")
    app.see("Report ready", timeout=SLOW)
    step("Choose JSON Export and generate it")
    app.tap("JSON Export")
    app.tap("Generate JSON Export")
    app.see("JSON Export generated.", timeout=SLOW)
    step("Delete the JSON export")
    row = app.driver.find_elements("-android uiautomator", 'new UiSelector().descriptionStartsWith("Delete JSON Export report")')
    assert row, "the JSON export should be listed"
    row[0].click()
    app.see("Delete report?")
    app.tap("Delete report")
