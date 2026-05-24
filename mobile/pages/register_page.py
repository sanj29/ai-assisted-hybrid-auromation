"""
mobile/pages/register_page.py
Page object for the Patient Portal Register screen.
Source: app/register.tsx
"""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

try:
    from appium.webdriver.common.appiumby import AppiumBy
    HAS_APPIUM = True
except ImportError:
    HAS_APPIUM = False

from mobile.pages.base_page import MobileBasePage


class RegisterPage(MobileBasePage):
    """
    Register screen UI elements (app/register.tsx):
      - Back button
      - First Name, Last Name, Phone, Date of Birth, Email fields
      - Password + Confirm Password fields
      - Password hint indicators (length, uppercase, special char, digit)
      - Create Account button
      - Error banner
      - Terms of Service / Privacy Policy links
    """

    LOCATORS = {
        # ── Navigation ─────────────────────────────────────────
        "back_btn":             (AppiumBy.ACCESSIBILITY_ID, "arrow-back"),

        # ── Form fields (label prop on TextField component) ────
        "first_name_input":     (AppiumBy.ACCESSIBILITY_ID, "First Name"),
        "last_name_input":      (AppiumBy.ACCESSIBILITY_ID, "Last Name"),
        "phone_input":          (AppiumBy.ACCESSIBILITY_ID, "Phone"),
        "dob_input":            (AppiumBy.ACCESSIBILITY_ID, "Date of Birth"),
        "email_input":          (AppiumBy.ACCESSIBILITY_ID, "Email"),
        "password_input":       (AppiumBy.ACCESSIBILITY_ID, "Password"),
        "confirm_password_input":(AppiumBy.ACCESSIBILITY_ID, "Confirm Password"),

        # ── Country code picker ────────────────────────────────
        "country_code_btn":     (AppiumBy.ACCESSIBILITY_ID, "+1"),

        # ── Password hint rows ─────────────────────────────────
        "hint_length":          (AppiumBy.ACCESSIBILITY_ID, "At least 8 characters"),
        "hint_uppercase":       (AppiumBy.ACCESSIBILITY_ID, "One uppercase letter"),
        "hint_special":         (AppiumBy.ACCESSIBILITY_ID, "One special character"),
        "hint_digit":           (AppiumBy.ACCESSIBILITY_ID, "One numerical digit"),

        # ── Footer ─────────────────────────────────────────────
        "create_account_btn":   (AppiumBy.ACCESSIBILITY_ID, "Create Account"),
        "error_banner":         (AppiumBy.XPATH, '//*[contains(@text, "Please fill") or contains(@text, "Password must") or contains(@text, "do not match") or contains(@text, "failed")]'),
        "terms_link":           (AppiumBy.ACCESSIBILITY_ID, "Terms of Service"),
        "privacy_link":         (AppiumBy.ACCESSIBILITY_ID, "Privacy Policy"),

        # ── Android XPath fallbacks ────────────────────────────
        "first_name_android":   (AppiumBy.XPATH, '//android.widget.EditText[@hint="John"]'),
        "last_name_android":    (AppiumBy.XPATH, '//android.widget.EditText[@hint="Doe"]'),
        "email_android":        (AppiumBy.XPATH, '//android.widget.EditText[@hint="name@example.com"]'),
        "create_btn_android":   (AppiumBy.XPATH, '//*[@text="Create Account" and @clickable="true"]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "first_name_ios":       (AppiumBy.IOS_PREDICATE, "label == 'First Name' AND elementType == 'TextField'"),
        "last_name_ios":        (AppiumBy.IOS_PREDICATE, "label == 'Last Name' AND elementType == 'TextField'"),
        "email_ios":            (AppiumBy.IOS_PREDICATE, "label == 'Email' AND elementType == 'TextField'"),
        "password_ios":         (AppiumBy.IOS_PREDICATE, "label == 'Password' AND elementType == 'SecureTextField'"),
        "create_btn_ios":       (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Create Account'`]"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("create_account_btn")

    def fill_registration_form(
        self,
        first_name: str,
        last_name: str,
        email: str,
        password: str,
        confirm_password: str,
        phone: str = "",
        dob: str = "",
    ):
        self.type_text("first_name_input", first_name)
        self.type_text("last_name_input", last_name)
        if phone:
            self.type_text("phone_input", phone)
        if dob:
            self.tap("dob_input")
        self.type_text("email_input", email)
        self.type_text("password_input", password)
        self.type_text("confirm_password_input", confirm_password)

    def tap_create_account(self):
        self.tap("create_account_btn")

    def tap_back(self):
        self.tap("back_btn")

    def get_error(self) -> str:
        return self.get_text("error_banner")

    def is_error_shown(self) -> bool:
        return self.is_displayed("error_banner")

    def is_hint_met(self, hint_key: str) -> bool:
        """Check if a password hint indicator is visually active (colour change only — use text presence as proxy)."""
        return self.is_displayed(hint_key)

    def register(self, first_name: str, last_name: str, email: str, password: str, confirm_password: str):
        self.fill_registration_form(first_name, last_name, email, password, confirm_password)
        self.tap_create_account()
