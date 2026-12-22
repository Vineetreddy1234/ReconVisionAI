"""Selenium end-to-end suite for the ReconVision AI web app.

Starts its own backend + web app on test ports (8002 / 5175, throwaway database), drives Chrome (or Edge)
through the whole application, saves a screenshot for every failure and writes an Excel analysis report
to tests/web_selenium/reports/. See README.md.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.webdriver.remote.webdriver import WebDriver

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # tests/ -> e2e_common

from e2e_common.excel_report import ExcelReport, step  # noqa: E402, F401  (step: fixture for every test)
from e2e_common.servers import Servers  # noqa: E402

from helpers import Account, App, api_register  # noqa: E402

RUN_DIR = HERE / "reports" / datetime.now().strftime("run-%Y%m%d-%H%M%S")
HEADLESS = os.environ.get("E2E_HEADLESS", "1") != "0"
BROWSER = os.environ.get("E2E_BROWSER", "chrome").lower()


def pytest_configure(config: pytest.Config) -> None:
    environment = {
        "Application": "ReconVision AI web app (React)",
        "Browser": f"{BROWSER.title()} ({'headless' if HEADLESS else 'visible'})",
        "Web URL": f"http://localhost:{os.environ.get('E2E_WEB_PORT', '5175')}",
        "API URL": f"http://localhost:{os.environ.get('E2E_BACKEND_PORT', '8002')}",
        "Test data": "Throwaway database and storage per run (your own data is never used)",
        "Artifacts": str(RUN_DIR),
    }
    config.pluginmanager.register(ExcelReport("Web (Selenium)", HERE / "reports", environment), "excel-report")


@pytest.fixture(scope="session")
def servers() -> Iterator[Servers]:
    started = Servers(run_dir=RUN_DIR)
    try:
        started.start_backend()
        started.start_web()
        yield started
    finally:
        started.stop_all()


@pytest.fixture(scope="session")
def driver() -> Iterator[WebDriver]:
    if BROWSER == "edge":
        options = webdriver.EdgeOptions()
    else:
        options = webdriver.ChromeOptions()
    if HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1366,900")
    options.add_argument("--disable-search-engine-choice-screen")
    browser = webdriver.Edge(options=options) if BROWSER == "edge" else webdriver.Chrome(options=options)
    browser.set_page_load_timeout(60)
    yield browser
    browser.quit()


@pytest.fixture
def app(driver: WebDriver, servers: Servers) -> App:
    """The browser on the web app, signed out, at a blank state."""
    page = App(driver, servers)
    page.reset()
    return page


@pytest.fixture(scope="module")
def account(servers: Servers) -> Account:
    """A fresh registered user for one test module (made through the API, so only the sign-up tests pay for the UI)."""
    return api_register(servers)


@pytest.fixture
def signed_in(app: App, account: Account) -> App:
    app.sign_in(account.email, account.password)
    return app


@pytest.hookimpl(hookwrapper=True, trylast=True)  # inside the report's wrapper: the screenshot exists before it reads
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):  # noqa: ANN201
    outcome = yield
    report = outcome.get_result()
    if report.failed and report.when in ("setup", "call"):
        browser: WebDriver | None = item.funcargs.get("driver") if hasattr(item, "funcargs") else None
        if browser is not None:
            shots = RUN_DIR / "screenshots"
            shots.mkdir(parents=True, exist_ok=True)
            path = shots / f"{item.name[:80].replace('/', '_')}.png"
            try:
                browser.save_screenshot(str(path))
                item.user_properties.append(("screenshot", str(path)))
            except Exception:  # noqa: BLE001 - a missing screenshot must never hide the real failure
                pass


@pytest.fixture(scope="session")
def pattern_image() -> Path:
    """A synthetic PNG (geometric pattern, no people), so the suite needs no personal images."""
    import cv2  # noqa: PLC0415 - the backend environment has OpenCV
    import numpy as np  # noqa: PLC0415

    path = RUN_DIR / "e2e-pattern.png"
    if not path.exists():
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        image = np.full((420, 420, 3), 235, np.uint8)
        for i in range(0, 420, 30):
            cv2.line(image, (i, 0), (420 - i, 420), (40 + i % 200, 90, 160), 3)
        cv2.circle(image, (210, 210), 90, (30, 30, 30), 6)
        cv2.putText(image, "E2E", (150, 225), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (20, 20, 200), 4)
        cv2.imwrite(str(path), image)
    return path


@pytest.fixture(scope="session")
def face_image() -> Path:
    """An authorized photo with a face, from E2E_FACE_IMAGE; face-detection checks are skipped without one."""
    value = os.environ.get("E2E_FACE_IMAGE", "")
    if not value or not Path(value).is_file():
        pytest.skip("set E2E_FACE_IMAGE to an authorized photo with a face to run face-detection checks")
    return Path(value)
