"""
mobile/pages/appointments_page.py
Page object for the Patient Portal Appointments screen.
Source: app/appointments.tsx (placeholder screen — next release)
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


class AppointmentsPage(MobileBasePage):
    """
    Appointments screen UI elements (app/appointments.tsx):
      - Header: "Appointments" title
      - Placeholder icon (today/calendar)
      - Placeholder title: "Appointments"
      - Placeholder body: "Appointment booking and history will be available in the next release."
      - Bottom navigation bar
    """

    LOCATORS = {
        # ── Header ─────────────────────────────────────────────
        "header_title":         (AppiumBy.ACCESSIBILITY_ID, "Appointments"),
        "placeholder_body":     (AppiumBy.ACCESSIBILITY_ID, "Appointment booking and history will be available in the next release."),

        # ── Bottom navigation ──────────────────────────────────
        "nav_home":             (AppiumBy.ACCESSIBILITY_ID, "home"),
        "nav_appointments":     (AppiumBy.ACCESSIBILITY_ID, "appointments"),
        "nav_prescriptions":    (AppiumBy.ACCESSIBILITY_ID, "prescriptions"),
        "nav_profile":          (AppiumBy.ACCESSIBILITY_ID, "profile"),

        # ── Android XPath fallbacks ────────────────────────────
        "header_title_android": (AppiumBy.XPATH, '//*[@text="Appointments"]'),
        "placeholder_android":  (AppiumBy.XPATH, '//*[contains(@text, "Appointment booking")]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "header_title_ios":     (AppiumBy.IOS_PREDICATE, "label == 'Appointments' AND elementType == 'StaticText'"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("header_title")

    def is_placeholder_shown(self) -> bool:
        return self.is_displayed("placeholder_body")

    def go_to_home(self):
        self.tap("nav_home")

    def go_to_prescriptions(self):
        self.tap("nav_prescriptions")

    def go_to_profile(self):
        self.tap("nav_profile")