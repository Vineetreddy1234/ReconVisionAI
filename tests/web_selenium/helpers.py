"""A small, readable layer over Selenium for the ReconVision AI web app.

Elements are found the way a person finds them: fields by their visible label, buttons by their text or
accessible name, messages by their text. Every lookup waits (React renders asynchronously).
"""

from __future__ import annotations

import time
from pathlib import Path

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

from e2e_common.api import Account, register  # noqa: F401  (re-exported for conftest/tests)
from e2e_common.servers import Servers

TIMEOUT = 20
SLOW = 120  # OSINT discovery and report generation


def literal(text: str) -> str:
    """`text` as an XPath string literal (handles both quote kinds)."""
    if "'" not in text:
        return f"'{text}'"
    if '"' not in text:
        return f'"{text}"'
    return "concat(" + ", \"'\", ".join(f"'{part}'" for part in text.split("'")) + ")"


def api_register(servers: Servers, prefix: str = "web") -> Account:
    return register(servers, prefix)


class App:
    def __init__(self, driver: WebDriver, servers: Servers) -> None:
        self.driver = driver
        self.servers = servers

    # --- navigation -----------------------------------------------------------------------------------

    def go(self, path: str) -> None:
        self.driver.get(self.servers.web_url + path)

    def reset(self) -> None:
        """Signed out, nothing remembered from the previous test."""
        self.go("/login")
        self.driver.execute_script("window.localStorage.clear(); window.sessionStorage.clear();")
        self.driver.delete_all_cookies()
        # A fresh navigation (not a reload of /login): a reload keeps the router's "return to <page>" memory
        # from the previous test's sign-out, and sign-in would then go there instead of the dashboard.
        self.driver.get("about:blank")
        self.go("/login")
        self.see("Sign in to your investigation workspace")

    @property
    def path(self) -> str:
        return self.driver.current_url.removeprefix(self.servers.web_url).split("?")[0]

    def wait_path(self, prefix: str, timeout: float = TIMEOUT) -> None:
        self._until(lambda: self.path.startswith(prefix), timeout, f"the address to become {prefix} (it is {self.path})")

    # --- finding things -------------------------------------------------------------------------------

    def _until(self, condition, timeout: float, what: str):  # noqa: ANN001, ANN202
        try:
            return WebDriverWait(self.driver, timeout, ignored_exceptions=(StaleElementReferenceException,)).until(
                lambda _driver: condition()
            )
        except TimeoutException:
            raise AssertionError(f"timed out after {timeout:.0f}s waiting for {what}") from None

    def _visible(self, xpath: str, scope: WebElement | None = None) -> list[WebElement]:
        root = scope or self.driver
        return [element for element in root.find_elements(By.XPATH, xpath) if element.is_displayed()]

    def find(self, xpath: str, what: str, timeout: float = TIMEOUT, scope: WebElement | None = None) -> WebElement:
        return self._until(lambda: (self._visible(xpath, scope) or [None])[0], timeout, what)

    def field(self, label: str, scope: WebElement | None = None, timeout: float = TIMEOUT) -> WebElement:
        """The input/textarea/select whose visible <label> says `label`."""

        def lookup() -> WebElement | None:
            for element in self._visible(f".//label[normalize-space()={literal(label)}]", scope):
                target = element.get_attribute("for")
                if target:
                    return self.driver.find_element(By.ID, target)
            return None

        return self._until(lookup, timeout, f'the "{label}" field')

    def button(self, name: str, scope: WebElement | None = None, timeout: float = TIMEOUT, exact: bool = True) -> WebElement:
        """A button by its text or aria-label (the name a screen reader announces)."""
        match = (
            f"normalize-space()={literal(name)} or @aria-label={literal(name)}"
            if exact
            else f"starts-with(normalize-space(), {literal(name)}) or starts-with(@aria-label, {literal(name)})"
        )
        xpath = f".//*[self::button or @role='button' or @role='tab' or @role='menuitem'][{match}]"
        return self.find(xpath, f'the "{name}" button', timeout, scope)

    def see(self, text: str, timeout: float = TIMEOUT, scope: WebElement | None = None) -> WebElement:
        """Wait until `text` is visible on the page (anywhere inside one element)."""
        xpath = f".//*[contains(normalize-space(.), {literal(text)})][not(*[contains(normalize-space(.), {literal(text)})])]"
        return self.find(xpath, f'"{text}" to appear', timeout, scope)

    def sees(self, text: str, timeout: float = 2) -> bool:
        try:
            self.see(text, timeout)
            return True
        except AssertionError:
            return False

    def gone(self, text: str, timeout: float = TIMEOUT) -> None:
        xpath = f"//*[contains(normalize-space(.), {literal(text)})][not(*[contains(normalize-space(.), {literal(text)})])]"
        self._until(lambda: not self._visible(xpath), timeout, f'"{text}" to disappear')

    def card(self, title: str) -> WebElement:
        """A Card (<section>) by its <h2> title, to scope lookups when labels repeat on a page."""
        return self.find(f"//section[header//h2[normalize-space()={literal(title)}]]", f'the "{title}" card')

    def dialog(self) -> WebElement:
        return self.find("//dialog[@open]", "a confirmation dialog")

    def heading(self) -> str:
        return self.find("//h1", "the page heading").text.strip()

    # --- acting ---------------------------------------------------------------------------------------

    def fill(self, label: str, value: str, scope: WebElement | None = None) -> WebElement:
        element = self.field(label, scope)
        self.click_element(element)  # also unlocks the read-only anti-autofill fields
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.DELETE)
        if value:
            element.send_keys(value)
        return element

    def click_element(self, element: WebElement) -> None:
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        try:
            element.click()
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", element)

    def click(self, name: str, scope: WebElement | None = None, timeout: float = TIMEOUT, exact: bool = True) -> None:
        """Click a button once it is enabled."""
        found = self.button(name, scope, timeout, exact)
        self._until(lambda: found.is_enabled() and found.get_attribute("aria-disabled") != "true", timeout,
                    f'the "{name}" button to be enabled')  # fmt: skip
        self.click_element(found)

    def link(self, text: str) -> None:
        """A link by its text; exact first, else one that contains it (rows also show dates and badges)."""
        exact = f"//a[normalize-space()={literal(text)} or @aria-label={literal(text)}]"
        partial = f"//a[contains(normalize-space(), {literal(text)})]"
        self.click_element(self._until(lambda: (self._visible(exact) or self._visible(partial) or [None])[0], TIMEOUT, f'the "{text}" link'))

    def tab(self, name: str) -> None:
        self.click(name, exact=False)  # "Usernames & OSINT" carries a count, e.g. "Usernames & OSINT2"

    def confirm(self, label: str) -> None:
        """Press the confirm button of the open confirmation dialog, then wait for it to close."""
        dialog = self.dialog()
        self.click(label, scope=dialog)
        self._until(lambda: not self._visible("//dialog[@open]"), SLOW, "the confirmation dialog to close")

    def select(self, label: str, option_text: str, scope: WebElement | None = None) -> None:
        element = self.field(label, scope)
        element.find_element(By.XPATH, f".//option[normalize-space()={literal(option_text)}]").click()

    def choose(self, aria_label: str, option_text: str) -> None:
        """Pick an option in a <select> named by aria-label (filters have no visible <label>)."""
        select = self.find(f"//select[@aria-label={literal(aria_label)}]", f'the "{aria_label}" list')
        select.find_element(By.XPATH, f".//option[normalize-space()={literal(option_text)}]").click()

    def gone_xpath(self, xpath: str, timeout: float = TIMEOUT) -> None:
        self._until(lambda: not self._visible(xpath), timeout, f"{xpath} to disappear")

    def upload(self, path: Path) -> None:
        self.driver.find_element(By.CSS_SELECTOR, "[data-testid='image-file-input']").send_keys(str(path))

    # --- flows used by many tests ---------------------------------------------------------------------

    def sign_in(self, identifier: str, password: str) -> None:
        self.reset()
        self.fill("Email or username", identifier)
        self.fill("Password", password)
        self.click("Sign in")
        self.wait_path("/dashboard")

    def sign_out(self) -> None:
        self.click("Account menu")
        self.click("Log out")
        self.wait_path("/login")

    def open_investigation(self, investigation_id: int, tab: str = "overview") -> None:
        self.go(f"/investigations/{investigation_id}?tab={tab}")
        self.find("//h1 | //*[@role='alert']", "the investigation (or its error)")

    def pause(self, seconds: float) -> None:
        time.sleep(seconds)
