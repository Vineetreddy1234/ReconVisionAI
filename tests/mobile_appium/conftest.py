"""Appium end-to-end suite for the ReconVision AI mobile app (Android, UiAutomator2).

Starts its own backend (listening on the network, throwaway database) and, in Expo Go mode, its own Metro
server pointed at that backend; then drives the app on an Android emulator or phone through Appium. Saves a
screenshot for every failure and writes an Excel analysis report to tests/mobile_appium/reports/.
See README.md for the one-time setup (Android SDK, Appium server, Expo Go or an APK).
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # tests/ -> e2e_common

from e2e_common.excel_report import ExcelReport, step  # noqa: E402, F401  (step: fixture for every test)
from e2e_common.servers import Servers, lan_ip  # noqa: E402

from helpers import Account, MobileApp, api_register  # noqa: E402

RUN_DIR = HERE / "reports" / datetime.now().strftime("run-%Y%m%d-%H%M%S")
APPIUM_URL = os.environ.get("E2E_APPIUM_URL", "http://127.0.0.1:4723")
APP_MODE = os.environ.get("E2E_APP", "expo-go")  # "expo-go" or "apk"
DEVICE = os.environ.get("E2E_DEVICE", "emulator")  # "emulator" or "phone"
# How the device reaches this computer: the emulator's alias for the host, or this PC's Wi-Fi address.
DEVICE_HOST = os.environ.get("E2E_DEVICE_HOST") or ("10.0.2.2" if DEVICE == "emulator" else lan_ip())
EXPO_GO_PACKAGE = "host.exp.exponent"
APP_PACKAGE = os.environ.get("E2E_APP_PACKAGE", "com.reconvision.ai")


def pytest_configure(config: pytest.Config) -> None:
    environment = {
        "Application": "ReconVision AI mobile app (Expo / React Native)",
        "Platform": f"Android ({DEVICE}), UiAutomator2",
        "App": "Expo Go" if APP_MODE == "expo-go" else f"Installed build ({APP_PACKAGE})",
        "Appium server": APPIUM_URL,
        "Backend (from the device)": f"http://{DEVICE_HOST}:{os.environ.get('E2E_BACKEND_PORT', '8002')}",
        "Test data": "Throwaway database and storage per run (your own data is never used)",
        "Artifacts": str(RUN_DIR),
    }
    config.pluginmanager.register(ExcelReport("Mobile (Appium)", HERE / "reports", environment), "excel-report")


def _appium_ready() -> str | None:
    try:
        with urllib.request.urlopen(f"{APPIUM_URL}/status", timeout=5) as response:
            return None if json.loads(response.read()).get("value", {}).get("ready", True) else "not ready"
    except OSError as error:
        return str(error)


@pytest.fixture(scope="session")
def servers() -> Iterator[Servers]:
    problem = _appium_ready()
    if problem:
        pytest.skip(f"Appium server not reachable at {APPIUM_URL} ({problem}). Start it with: appium")
    started = Servers(run_dir=RUN_DIR, backend_host="0.0.0.0")  # the device must reach it over the network
    try:
        started.start_backend()
        if APP_MODE == "expo-go":
            started.start_expo(f"http://{DEVICE_HOST}:{started.backend_port}")
        yield started
    finally:
        started.stop_all()


@pytest.fixture(scope="session")
def driver(servers: Servers):  # noqa: ANN201
    from appium import webdriver  # noqa: PLC0415
    from appium.options.android import UiAutomator2Options  # noqa: PLC0415

    options = UiAutomator2Options()
    options.platform_name = "Android"
    options.automation_name = "UiAutomator2"
    options.device_name = os.environ.get("E2E_DEVICE_NAME", "Android")
    if os.environ.get("E2E_UDID"):
        options.udid = os.environ["E2E_UDID"]
    options.new_command_timeout = 600
    options.auto_grant_permissions = True
    options.no_reset = True
    if APP_MODE == "apk":
        apk = os.environ.get("E2E_APK", "")
        if apk:
            options.app = apk
        options.app_package = APP_PACKAGE
        options.app_wait_activity = "*"
    else:
        options.app_package = EXPO_GO_PACKAGE
        options.app_activity = "host.exp.exponent.experience.HomeActivity"
        options.app_wait_activity = "*"
    session = webdriver.Remote(APPIUM_URL, options=options)
    session.implicitly_wait(0)
    yield session
    session.quit()


@pytest.fixture(scope="session")
def mobile(driver, servers: Servers) -> MobileApp:  # noqa: ANN001
    if APP_MODE == "expo-go":
        base, package = f"exp://{DEVICE_HOST}:{servers.expo_port}/--", EXPO_GO_PACKAGE
    else:
        base, package = "reconvision:/", APP_PACKAGE
    app = MobileApp(driver, servers, base, package)
    app.open_route("/login")  # the first load in Expo Go builds the JavaScript bundle: allow time
    app.see("ReconVision AI", timeout=300)
    return app


@pytest.fixture
def app(mobile: MobileApp) -> MobileApp:
    """The app on the sign-in screen, signed out."""
    mobile.sign_out_if_needed()
    return mobile


@pytest.fixture(scope="module")
def account(servers: Servers) -> Account:
    return api_register(servers, "mob")


@pytest.fixture
def signed_in(app: MobileApp, account: Account) -> MobileApp:
    app.sign_in(account.email, account.password)
    return app


@pytest.fixture(scope="session")
def pattern_image() -> Path:
    """A synthetic PNG (geometric pattern, no people), so the suite needs no personal images."""
    import cv2  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    path = RUN_DIR / "e2e-pattern.png"
    if not path.exists():
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        image = np.full((420, 420, 3), 235, np.uint8)
        for i in range(0, 420, 30):
            cv2.line(image, (i, 0), (420 - i, 420), (40 + i % 200, 90, 160), 3)
        cv2.circle(image, (210, 210), 90, (30, 30, 30), 6)
        cv2.imwrite(str(path), image)
    return path


@pytest.hookimpl(hookwrapper=True, trylast=True)  # inside the report's wrapper: the screenshot exists before it reads
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):  # noqa: ANN201
    outcome = yield
    report = outcome.get_result()
    if report.failed and report.when in ("setup", "call"):
        session = item.funcargs.get("driver") if hasattr(item, "funcargs") else None
        if session is not None:
            shots = RUN_DIR / "screenshots"
            shots.mkdir(parents=True, exist_ok=True)
            path = shots / f"{item.name[:80]}.png"
            try:
                session.get_screenshot_as_file(str(path))
                item.user_properties.append(("screenshot", str(path)))
            except Exception:  # noqa: BLE001 - a missing screenshot must never hide the real failure
                pass
