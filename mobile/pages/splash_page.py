"""
mobile/pages/splash_page.py
Page object for the Patient Portal Splash / Landing screen.
Source: app/splash.tsx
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


class SplashPage(MobileBasePage):
    """
    Splash screen UI elements:
      - App headline: "Patient Portal"
      - Subheadline: "Your health, in your hands."
      - Preview card: "Daily Vitals"
      - Trust badge: "End-to-End Encrypted"
      - Create Account button (PrimaryButton)
      - Sign In button (PrimaryButton, secondary variant)
    """

    LOCATORS = {
        # ── Primary (accessibility labels) ────────────────────
        "headline":             (AppiumBy.ACCESSIBILITY_ID, "Patient Portal"),
        "subheadline":          (AppiumBy.ACCESSIBILITY_ID, "Your health, in your hands."),
        "create_account_btn":   (AppiumBy.ACCESSIBILITY_ID, "Create Account"),
        "sign_in_btn":          (AppiumBy.ACCESSIBILITY_ID, "Sign In"),
        "trust_badge":          (AppiumBy.ACCESSIBILITY_ID, "End-to-End Encrypted"),
        "preview_card_title":   (AppiumBy.ACCESSIBILITY_ID, "Daily Vitals"),
        "preview_card_sub":     (AppiumBy.ACCESSIBILITY_ID, "Last synced 2m ago"),

        # ── Android XPath fallbacks ────────────────────────────
        "headline_android":         (AppiumBy.XPATH, '//*[@text="Patient Portal"]'),
        "create_account_android":   (AppiumBy.XPATH, '//*[@text="Create Account" and @clickable="true"]'),
        "sign_in_android":          (AppiumBy.XPATH, '//*[@text="Sign In" and @clickable="true"]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "create_account_ios": (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Create Account'`]"),
        "sign_in_ios":        (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Sign In'`]"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("headline")

    def tap_create_account(self):
        self.tap("create_account_btn")

    def tap_sign_in(self):
        self.tap("sign_in_btn")
