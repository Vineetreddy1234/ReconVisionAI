"""A small, readable layer over Appium (Android, UiAutomator2) for the ReconVision AI mobile app.

React Native's accessibilityLabel becomes Android's content-desc, so fields and buttons are found by
the same words a screen reader announces ("Email or username", "Sign in"); messages by their text.
Off-screen elements are scrolled into view first.
"""

from __future__ import annotations

import base64
import re
import time
from pathlib import Path

from appium.webdriver.common.appiumby import AppiumBy
from appium.webdriver.webdriver import WebDriver
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException, WebDriverException
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

from e2e_common.api import Account, register  # noqa: F401  (re-exported for conftest/tests)
from e2e_common.servers import Servers

TIMEOUT = 25
SLOW = 150  # OSINT discovery, report generation, first bundle load in Expo Go


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def api_register(servers: Servers, prefix: str = "mob") -> Account:
    return register(servers, prefix)


class MobileApp:
    def __init__(self, driver: WebDriver, servers: Servers, route_base: str, package: str) -> None:
        self.driver = driver
        self.servers = servers
        self.route_base = route_base  # "exp://<host>:<port>/--" (Expo Go) or "reconvision:/" (installed build)
        self.package = package

    # --- navigation -----------------------------------------------------------------------------------

    def open_route(self, path: str) -> None:
        """Jump straight to a screen by deep link, e.g. '/register' or '/investigations/3/osint'."""
        self.driver.execute_script("mobile: deepLink", {"url": f"{self.route_base}{path}", "package": self.package})
        time.sleep(1.0)

    def back(self) -> None:
        self.driver.back()

    def tab(self, title: str) -> None:
        """Bottom tab bar: Home, Investigations, Profile."""
        self.tap_text(title, exact=True, last=True)

    # --- finding things -------------------------------------------------------------------------------

    def _until(self, condition, timeout: float, what: str):  # noqa: ANN001, ANN202
        try:
            return WebDriverWait(self.driver, timeout, poll_frequency=0.4,
                                 ignored_exceptions=(StaleElementReferenceException, NoSuchElementException)).until(
                lambda _driver: condition()
            )  # fmt: skip
        except TimeoutException:
            raise AssertionError(f"timed out after {timeout:.0f}s waiting for {what}") from None

    def _scroll_to(self, selector: str) -> WebElement | None:
        try:
            return self.driver.find_element(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f"new UiScrollable(new UiSelector().scrollable(true).instance(0)).setMaxSearchSwipes(8).scrollIntoView({selector})",
            )
        except (NoSuchElementException, WebDriverException):
            return None

    def _one(self, selector: str, last: bool = False) -> WebElement | None:
        found = self.driver.find_elements(AppiumBy.ANDROID_UIAUTOMATOR, selector)
        if found:
            return found[-1] if last else found[0]
        return self._scroll_to(selector)

    def by_label(self, label: str, timeout: float = TIMEOUT, last: bool = False) -> WebElement:
        """An element by its accessibility label (content-desc)."""
        return self._until(lambda: self._one(f"new UiSelector().description({_quote(label)})", last), timeout, f'"{label}"')

    def field(self, label: str, timeout: float = TIMEOUT) -> WebElement:
        selector = f'new UiSelector().className("android.widget.EditText").description({_quote(label)})'
        return self._until(lambda: self._one(selector), timeout, f'the "{label}" field')

    def see(self, text: str, timeout: float = TIMEOUT) -> WebElement:
        """Wait until `text` is on screen (in a text or an accessibility label), scrolling if needed."""
        options = (f"new UiSelector().textContains({_quote(text)})", f"new UiSelector().descriptionContains({_quote(text)})")
        return self._until(lambda: next((e for e in (self._one(s) for s in options) if e is not None), None), timeout, f'"{text}"')

    def sees(self, text: str, timeout: float = 3) -> bool:
        try:
            self.see(text, timeout)
            return True
        except AssertionError:
            return False

    def gone(self, text: str, timeout: float = TIMEOUT) -> None:
        def absent() -> bool:
            return not self.driver.find_elements(AppiumBy.ANDROID_UIAUTOMATOR, f"new UiSelector().textContains({_quote(text)})")

        self._until(absent, timeout, f'"{text}" to disappear')

    # --- acting ---------------------------------------------------------------------------------------

    def fill(self, label: str, value: str) -> WebElement:
        element = self.field(label)
        element.click()
        element.clear()
        if value:
            element.send_keys(value)
        self.hide_keyboard()
        return element

    def tap(self, label: str, timeout: float = TIMEOUT, last: bool = False) -> None:
        """Tap a button by its accessibility label once it is enabled."""
        element = self.by_label(label, timeout, last)
        self._until(lambda: element.get_attribute("enabled") == "true", timeout, f'"{label}" to be enabled')
        element.click()

    def tap_text(self, text: str, exact: bool = False, last: bool = False, timeout: float = TIMEOUT) -> None:
        how = "text" if exact else "textContains"
        element = self._until(lambda: self._one(f"new UiSelector().{how}({_quote(text)})", last), timeout, f'"{text}"')
        element.click()

    def enabled(self, label: str) -> bool:
        return self.by_label(label).get_attribute("enabled") == "true"

    def checked(self, label: str) -> bool:
        return self.by_label(label).get_attribute("checked") == "true"

    def alert_button(self, text: str) -> None:
        """A native Android dialog button (shown in capitals on many devices)."""
        pattern = "(?i)" + re.escape(text)
        self.tap_text_regex(pattern)

    def tap_text_regex(self, pattern: str) -> None:
        selector = f"new UiSelector().textMatches({_quote(pattern)})"
        self._until(lambda: (self.driver.find_elements(AppiumBy.ANDROID_UIAUTOMATOR, selector) or [None])[0], TIMEOUT, pattern).click()

    def hide_keyboard(self) -> None:
        try:
            if self.driver.is_keyboard_shown():
                self.driver.hide_keyboard()
        except WebDriverException:
            pass

    def push_image(self, local: Path, name: str) -> str:
        """Copy an image to the device's Pictures folder and index it, so the photo picker can show it."""
        remote = f"/sdcard/Pictures/{name}"
        self.driver.push_file(remote, base64.b64encode(local.read_bytes()).decode())
        try:
            self.driver.execute_script("mobile: shell", {"command": "am", "args": [
                "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{remote}"]})  # fmt: skip
        except WebDriverException:
            pass  # needs appium --allow-insecure adb_shell; newer Androids index /sdcard/Pictures by themselves
        return remote

    # --- flows used by many tests ---------------------------------------------------------------------

    def sign_out_if_needed(self) -> None:
        self.open_route("/profile")
        if self.sees("Account details", timeout=4):
            self.tap("Log out")
            self.alert_button("Log out")
        self.open_route("/login")
        self.see("Sign in to your investigation workspace", timeout=SLOW)

    def sign_in(self, identifier: str, password: str) -> None:
        self.sign_out_if_needed()
        self.fill("Email or username", identifier)
        self.fill("Password", password)
        self.tap("Sign in")
        self.see("An overview of your investigations.")
