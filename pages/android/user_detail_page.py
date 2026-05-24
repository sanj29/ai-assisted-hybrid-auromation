"""
pages/user_detail_page.py

Page object for the Android native User Detail screen consumed by the
SCRUM-43 (User Detail API Integration) test module.

Methods exposed (matching SCRUM-43 test usages):
    - open_user_detail_screen()
    - clear_all_fields()
    - enter_full_name(value), enter_age(value), enter_email(value)
    - submit()
    - is_on_user_detail_screen()
    - is_app_responsive()
    - get_displayed_name(), get_displayed_email()
"""
from __future__ import annotations

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class UserDetailPage:
    DEFAULT_TIMEOUT = 10

    LOCATORS = {
        "screen_root":      (AppiumBy.ACCESSIBILITY_ID, "user-detail-screen"),
        "open_button":      (AppiumBy.ACCESSIBILITY_ID, "open-user-detail"),

        "full_name_field":  (AppiumBy.ACCESSIBILITY_ID, "Full Name"),
        "age_field":        (AppiumBy.ACCESSIBILITY_ID, "Age"),
        "email_field":      (AppiumBy.ACCESSIBILITY_ID, "Email"),

        "submit_button":    (AppiumBy.ACCESSIBILITY_ID, "Save"),

        "displayed_name":   (AppiumBy.ACCESSIBILITY_ID, "user-detail-name"),
        "displayed_email":  (AppiumBy.ACCESSIBILITY_ID, "user-detail-email"),
    }

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, self.DEFAULT_TIMEOUT)

    def _find(self, name: str):
        return self.driver.find_element(*self.LOCATORS[name])

    def _safe_find(self, name: str, timeout: int = 3):
        try:
            return WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located(self.LOCATORS[name])
            )
        except (TimeoutException, NoSuchElementException, WebDriverException):
            return None

    # ── Navigation ──────────────────────────────────────────────────────
    def open_user_detail_screen(self) -> None:
        """
        Tap the entry point that leads to the user-detail screen. If the
        screen is already showing, this is a no-op.
        """
        if self._safe_find("screen_root", timeout=1) is not None:
            return
        opener = self._safe_find("open_button", timeout=2)
        if opener is not None:
            opener.click()

    # ── Fields ──────────────────────────────────────────────────────────
    def clear_all_fields(self) -> None:
        for name in ("full_name_field", "age_field", "email_field"):
            el = self._safe_find(name, timeout=2)
            if el is not None:
                try:
                    el.clear()
                except WebDriverException:
                    pass

    def enter_full_name(self, value: str) -> None:
        self._find("full_name_field").send_keys(value)

    def enter_age(self, value: str) -> None:
        self._find("age_field").send_keys(str(value))

    def enter_email(self, value: str) -> None:
        self._find("email_field").send_keys(value)

    # ── Actions ─────────────────────────────────────────────────────────
    def submit(self) -> None:
        self._find("submit_button").click()

    # ── State ───────────────────────────────────────────────────────────
    def is_on_user_detail_screen(self) -> bool:
        return self._safe_find("screen_root", timeout=2) is not None

    def is_app_responsive(self) -> bool:
        """
        Best-effort responsiveness check: query the page source. If the call
        succeeds, the driver is alive and the app is reachable.
        """
        try:
            _ = self.driver.page_source
            return True
        except WebDriverException:
            return False

    # ── Read-back ───────────────────────────────────────────────────────
    def get_displayed_name(self) -> str:
        el = self._safe_find("displayed_name", timeout=2)
        return (el.text or "") if el is not None else ""

    def get_displayed_email(self) -> str:
        el = self._safe_find("displayed_email", timeout=2)
        return (el.text or "") if el is not None else ""
