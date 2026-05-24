"""
mobile/pages/login_page.py
Page objects for the Patient Portal Login screen.
Source: app/login.tsx — React Native (Expo) app.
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

from mobile.pages.base_page import MobileBasePage, HybridBasePage


class LoginPageNative(MobileBasePage):
    """
    Native login screen — Patient Portal (ai-sdlc-patient-portal).

    UI elements from app/login.tsx:
      - Back arrow (arrow-back icon)
      - Email TextField
      - Password TextField with show/hide toggle
      - Sign In button
      - Forgot password? link
      - Create an account link
      - Root-level error message (setError("root", ...))
    """

    LOCATORS = {
        # ── Primary (accessibility labels set by React Native TextField label prop) ──
        "back_btn":           (AppiumBy.ACCESSIBILITY_ID, "arrow-back"),
        "email_input":        (AppiumBy.ACCESSIBILITY_ID, "Email"),
        "password_input":     (AppiumBy.ACCESSIBILITY_ID, "Password"),
        "show_password_btn":  (AppiumBy.ACCESSIBILITY_ID, "visibility"),
        "sign_in_btn":        (AppiumBy.ACCESSIBILITY_ID, "Sign In"),
        "forgot_password_btn":(AppiumBy.ACCESSIBILITY_ID, "Forgot password?"),
        "create_account_link":(AppiumBy.ACCESSIBILITY_ID, "Create an account"),
        "error_message":      (AppiumBy.XPATH, '//*[@accessibilityRole="alert"]'),

        # ── Android fallbacks (XPath by text) ─────────────────
        "email_input_android":    (AppiumBy.XPATH, '//android.widget.EditText[@text="" or @hint="Email"]'),
        "password_input_android": (AppiumBy.XPATH, '//android.widget.EditText[@password="true"]'),
        "sign_in_btn_android":    (AppiumBy.XPATH, '//*[@text="Sign In" and @clickable="true"]'),
        "error_android":          (AppiumBy.XPATH, '//*[contains(@text, "Incorrect email") or contains(@text, "Please try again")]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "email_input_ios":    (AppiumBy.IOS_PREDICATE, "label == 'Email' AND elementType == 'TextField'"),
        "password_input_ios": (AppiumBy.IOS_PREDICATE, "label == 'Password' AND elementType == 'SecureTextField'"),
        "sign_in_btn_ios":    (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Sign In'`]"),
        "error_ios":          (AppiumBy.IOS_PREDICATE, "elementType == 'StaticText' AND value CONTAINS 'Incorrect'"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("sign_in_btn")

    def login(self, email: str, password: str):
        self.type_text("email_input", email)
        self.type_text("password_input", password)
        self.tap("sign_in_btn")

    def get_error(self) -> str:
        return self.get_text("error_message")

    def is_error_shown(self) -> bool:
        return self.is_displayed("error_message")

    def toggle_password_visibility(self):
        self.tap("show_password_btn")

    def tap_forgot_password(self):
        self.tap("forgot_password_btn")

    def tap_create_account(self):
        self.tap("create_account_link")

    def tap_back(self):
        self.tap("back_btn")


class LoginPageHybrid(HybridBasePage):
    """Login screen for hybrid WebView context."""

    LOCATORS = {
        "email_input":        "[data-testid='login-email']",
        "password_input":     "[data-testid='login-password']",
        "show_password_btn":  "[data-testid='login-show-password']",
        "sign_in_btn":        "[data-testid='login-submit']",
        "forgot_password_btn":"[data-testid='forgot-password']",
        "create_account_link":"[data-testid='create-account']",
        "error_message":      "[data-testid='login-error']",
    }

    def login(self, email: str, password: str):
        self.fill("email_input", email)
        self.fill("password_input", password)
        self.click("sign_in_btn")

    def get_error(self) -> str:
        return self.text("error_message")

    def is_error_shown(self) -> bool:
        return self.is_visible("error_message")
