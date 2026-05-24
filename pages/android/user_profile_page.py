"""
pages/user_profile_page.py

Page object for the Android native User Profile screen, modelled after
``app/profile.tsx`` and ``app/profile-edit.tsx`` in the patient-portal mobile
app, and aligned with the richer ``mobile/pages/profile_page.py`` POM.

This module is a thin scaffold: methods perform basic find / click / send_keys
calls so that tests collect cleanly and have a uniform method surface. Locator
identifiers reflect the accessibility labels the React Native screens are
likely to expose (and fall back to plausible Android resource-IDs).

Methods exposed (matching SCRUM-7 test usages):
    - is_loaded()
    - clear_all_fields()
    - enter_full_name(value), enter_email(value), enter_phone(value),
      enter_bio(value)
    - tap_save_button(), tap_edit_profile_button()
    - is_validation_error_displayed(), get_validation_error_message()
    - is_save_success_toast_displayed()
    - get_persisted_full_name(), get_persisted_email(), get_persisted_phone()
    - is_app_crashed(), is_edit_mode_active()
    - locator properties used by ``scroll_to_element``:
        full_name_field_locator, bio_field_locator, phone_field_locator,
        save_button_locator, success_toast_locator, validation_error_locator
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


class UserProfilePage:
    DEFAULT_TIMEOUT = 10

    # ── Locators (logical → (by, value)) ────────────────────────────────
    LOCATORS = {
        # Screen / chrome
        "screen_root":         (AppiumBy.ACCESSIBILITY_ID, "user-profile-screen"),
        "edit_button":         (AppiumBy.ACCESSIBILITY_ID, "Edit"),
        "save_button":         (AppiumBy.ACCESSIBILITY_ID, "Save"),
        "cancel_button":       (AppiumBy.ACCESSIBILITY_ID, "Cancel"),
        "edit_mode_marker":    (AppiumBy.ACCESSIBILITY_ID, "profile-edit-mode"),

        # Editable inputs
        "full_name_field":     (AppiumBy.ACCESSIBILITY_ID, "Full Name"),
        "email_field":         (AppiumBy.ACCESSIBILITY_ID, "Email Address"),
        "phone_field":         (AppiumBy.ACCESSIBILITY_ID, "Phone Number"),
        "bio_field":           (AppiumBy.ACCESSIBILITY_ID, "Bio"),

        # Persisted-value display nodes
        "displayed_full_name": (AppiumBy.ACCESSIBILITY_ID, "profile-full-name"),
        "displayed_email":     (AppiumBy.ACCESSIBILITY_ID, "profile-email"),
        "displayed_phone":     (AppiumBy.ACCESSIBILITY_ID, "profile-phone"),

        # Feedback / state
        "validation_error":    (AppiumBy.ACCESSIBILITY_ID, "profile-validation-error"),
        "success_toast":       (AppiumBy.ACCESSIBILITY_ID, "Profile updated successfully."),
        "crash_dialog":        (
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().textContains("isn\'t responding")',
        ),
    }

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, self.DEFAULT_TIMEOUT)

    # ── Locator accessors used by tests for scroll helpers ──────────────
    @property
    def full_name_field_locator(self):
        return self.LOCATORS["full_name_field"]

    @property
    def bio_field_locator(self):
        return self.LOCATORS["bio_field"]

    @property
    def phone_field_locator(self):
        return self.LOCATORS["phone_field"]

    @property
    def save_button_locator(self):
        return self.LOCATORS["save_button"]

    @property
    def success_toast_locator(self):
        return self.LOCATORS["success_toast"]

    @property
    def validation_error_locator(self):
        return self.LOCATORS["validation_error"]

    # ── Internals ───────────────────────────────────────────────────────
    def _find(self, name: str):
        return self.driver.find_element(*self.LOCATORS[name])

    def _safe_find(self, name: str, timeout: int = 3):
        try:
            return WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located(self.LOCATORS[name])
            )
        except (TimeoutException, NoSuchElementException, WebDriverException):
            return None

    # ── State / readiness ───────────────────────────────────────────────
    def is_loaded(self) -> bool:
        return self._safe_find("screen_root", timeout=self.DEFAULT_TIMEOUT) is not None

    def is_edit_mode_active(self) -> bool:
        return self._safe_find("edit_mode_marker", timeout=2) is not None

    # ── Field interactions ──────────────────────────────────────────────
    def clear_all_fields(self) -> None:
        for name in ("full_name_field", "email_field", "phone_field", "bio_field"):
            el = self._safe_find(name, timeout=2)
            if el is not None:
                try:
                    el.clear()
                except WebDriverException:
                    pass

    def enter_full_name(self, value: str) -> None:
        self._find("full_name_field").send_keys(value)

    def enter_email(self, value: str) -> None:
        self._find("email_field").send_keys(value)

    def enter_phone(self, value: str) -> None:
        self._find("phone_field").send_keys(value)

    def enter_bio(self, value: str) -> None:
        self._find("bio_field").send_keys(value)

    # ── Buttons ─────────────────────────────────────────────────────────
    def tap_save_button(self) -> None:
        self._find("save_button").click()

    def tap_edit_profile_button(self) -> None:
        self._find("edit_button").click()

    # ── Feedback ────────────────────────────────────────────────────────
    def is_validation_error_displayed(self) -> bool:
        el = self._safe_find("validation_error", timeout=2)
        return bool(el and el.is_displayed())

    def get_validation_error_message(self) -> str:
        el = self._safe_find("validation_error", timeout=2)
        return (el.text or "") if el is not None else ""

    def is_save_success_toast_displayed(self) -> bool:
        el = self._safe_find("success_toast", timeout=2)
        return bool(el and el.is_displayed())

    def is_app_crashed(self) -> bool:
        return self._safe_find("crash_dialog", timeout=1) is not None

    # ── Persisted (rendered-back) values ────────────────────────────────
    def get_persisted_full_name(self) -> str:
        el = self._safe_find("displayed_full_name", timeout=2)
        return (el.text or "") if el is not None else ""

    def get_persisted_email(self) -> str:
        el = self._safe_find("displayed_email", timeout=2)
        return (el.text or "") if el is not None else ""

    def get_persisted_phone(self) -> str:
        el = self._safe_find("displayed_phone", timeout=2)
        return (el.text or "") if el is not None else ""
