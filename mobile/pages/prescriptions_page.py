"""
mobile/pages/prescriptions_page.py
Page object for the Patient Portal Prescriptions screen.
Source: app/prescriptions.tsx (placeholder screen — pending backend integration)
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


class PrescriptionsPage(MobileBasePage):
    """
    Prescriptions screen UI elements (app/prescriptions.tsx):
      - Header: "Prescriptions" title
      - Placeholder icon (medication)
      - Placeholder title: "Prescriptions"
      - Placeholder body: "Prescription management and refill requests will be available after backend integration."
      - Bottom navigation bar
    """

    LOCATORS = {
        # ── Header ─────────────────────────────────────────────
        "header_title":         (AppiumBy.ACCESSIBILITY_ID, "Prescriptions"),
        "placeholder_body":     (AppiumBy.ACCESSIBILITY_ID, "Prescription management and refill requests will be available after backend integration."),

        # ── Bottom navigation ──────────────────────────────────
        "nav_home":             (AppiumBy.ACCESSIBILITY_ID, "home"),
        "nav_appointments":     (AppiumBy.ACCESSIBILITY_ID, "appointments"),
        "nav_prescriptions":    (AppiumBy.ACCESSIBILITY_ID, "prescriptions"),
        "nav_profile":          (AppiumBy.ACCESSIBILITY_ID, "profile"),

        # ── Android XPath fallbacks ────────────────────────────
        "header_title_android": (AppiumBy.XPATH, '//*[@text="Prescriptions"]'),
        "placeholder_android":  (AppiumBy.XPATH, '//*[contains(@text, "Prescription management")]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "header_title_ios":     (AppiumBy.IOS_PREDICATE, "label == 'Prescriptions' AND elementType == 'StaticText'"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("header_title")

    def is_placeholder_shown(self) -> bool:
        return self.is_displayed("placeholder_body")

    def go_to_home(self):
        self.tap("nav_home")

    def go_to_appointments(self):
        self.tap("nav_appointments")

    def go_to_profile(self):
        self.tap("nav_profile")