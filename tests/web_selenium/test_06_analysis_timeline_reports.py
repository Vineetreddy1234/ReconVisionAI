"""Analysis, Timeline, Reports & Audit"""

import pytest

from e2e_common.api import add_username, create_investigation, unique
from helpers import SLOW, App, api_register


@pytest.fixture
def case(app: App, servers):  # noqa: ANN201
    """An investigation with two usernames, so evidence, timeline and reports have something to show."""
    account = api_register(servers, "analysis")
    investigation = create_investigation(servers, account, unique("Analysis"), "Built by the Selenium suite.")
    for username in ("alpha_one", "bravo_two"):
        add_username(servers, account, investigation["id"], username)
    app.sign_in(account.email, account.password)
    return account, investigation


def test_evidence_rebuild_and_filters(app: App, case, step) -> None:
    """Evidence: 'Rebuild now' processes the records; filters narrow the list"""
    _, investigation = case
    app.open_investigation(investigation["id"], "analysis")
    evidence = app.card("Evidence")
    step("Rebuild now")
    app.click("Rebuild now", scope=evidence)
    app.see("Processing finished.", timeout=SLOW)
    step("The searched usernames are evidence items")
    app.see("alpha_one", scope=evidence)
    step("Filter by type 'Image' (none uploaded)")
    app.choose("Evidence type", "Image")
    app.see("No evidence matches this filter.")


def test_correlations_and_graph_views(app: App, case, step) -> None:
    """Correlations and Graph views open from the Analysis tab"""
    _, investigation = case
    app.open_investigation(investigation["id"], "analysis")
    step("Analysis views > Correlations")
    app.click("Correlations", scope=app.find("//*[@role='tablist'][@aria-label='Analysis views']", "the analysis views"))
    app.card("Correlations")
    assert "view=correlations" in app.driver.current_url
    step("Analysis views > Graph")
    app.click("Graph", scope=app.find("//*[@role='tablist'][@aria-label='Analysis views']", "the analysis views"))
    graph = app.card("Investigation Graph")
    step("The graph shows the investigation's nodes")
    app.find("//*[@aria-label='Investigation graph canvas']", "the graph canvas", SLOW)
    app.button("Refresh", scope=graph)


def test_timeline_sync_and_filters(app: App, case, step) -> None:
    """Timeline: 'Sync Timeline' records events; the category filter works"""
    _, investigation = case
    app.open_investigation(investigation["id"], "timeline")
    timeline = app.card("Investigation Timeline")
    step("Sync Timeline")
    app.click("Sync Timeline", scope=timeline)
    app.see("Timeline synchronized.", timeout=SLOW)
    step("Filter by category 'Discovery', then back to 'All'")
    categories = app.find("//*[@role='group'][@aria-label='Timeline category']", "the category filter")
    app.click("Discovery", scope=categories)
    app.click("All", scope=categories)


def test_generate_and_delete_reports(app: App, case, step) -> None:
    """Reports: generate a PDF and a JSON export, see them listed, delete one"""
    _, investigation = case
    app.open_investigation(investigation["id"], "reports")
    reports = app.card("Reports")
    step("Generate PDF Report")
    app.click("Generate PDF Report", scope=reports)
    app.see("Report ready", timeout=SLOW)
    app.see("PDF Report generated.")
    step("Choose JSON Export and generate it")
    app.click_element(app.find("//label[.//*[normalize-space()='JSON Export'] or normalize-space()='JSON Export']", "the JSON Export option"))
    app.click("Generate JSON Export", scope=reports)
    app.see("JSON Export generated.", timeout=SLOW)
    step("Both are listed under Existing reports")
    rows = app.driver.find_elements("xpath", "//tr[contains(@aria-label, ' report ')]")
    assert len(rows) >= 2, f"expected 2 reports in the list, found {len(rows)}"
    step("Delete the JSON export and confirm")
    json_row = app.find("//tr[starts-with(@aria-label, 'JSON Export report')]", "the JSON report row")
    report_label = json_row.get_attribute("aria-label")
    app.click(f"Delete {report_label}")
    app.see("Delete report?", scope=app.dialog())
    app.confirm("Delete report")
    app.gone_xpath(f"//tr[@aria-label='{report_label}']")


def test_audit_log_lists_and_pages(app: App, servers, case, step) -> None:
    """Audit Log lists the investigation's actions, 10 per page"""
    account, investigation = case
    step("Make more than 10 audited actions (usernames added through the API)")
    for number in range(10):
        add_username(servers, account, investigation["id"], f"audit_{number}")
    app.open_investigation(investigation["id"], "audit")
    audit = app.card("Audit Log")
    app.find(".//table", "the audit table", scope=audit)
    app.see("You", scope=audit)
    pages = app.find("//nav[@aria-label='Audit log pages']", "the audit pager")
    step("Go to page 2")
    app.click("Page 2", scope=pages)
    assert app.button("Page 2", scope=pages).get_attribute("aria-current") == "page"
