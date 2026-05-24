"""
mobile/pages/home_page.py
Page object for the Patient Portal Home / Dashboard screen.
Source: app/home.tsx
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


class HomePage(MobileBasePage):
    """
    Home / Dashboard screen UI elements (app/home.tsx):
      - Header: "Health Portal" title + Notifications bell
      - Welcome block: "Good morning, <name>." + "Here's your health summary."
      - Trust badge: "End-to-End Encrypted"
      - Appointment card: "Cardiology Visit" / "10:00 AM" / "TOMORROW" badge
      - Lab results card: "Blood test results available" / "View Report" link
      - Vitals grid: Heart Rate (72 bpm) + Sleep (7.5 hrs)
      - Metric rows (scrollable)
      - Bottom navigation bar
    """

    LOCATORS = {
        # ── Header ─────────────────────────────────────────────
        "header_title":         (AppiumBy.ACCESSIBILITY_ID, "Health Portal"),
        "notifications_btn":    (AppiumBy.ACCESSIBILITY_ID, "notifications"),

        # ── Welcome block ──────────────────────────────────────
        "welcome_sub":          (AppiumBy.ACCESSIBILITY_ID, "Here's your health summary."),
        "trust_badge":          (AppiumBy.ACCESSIBILITY_ID, "End-to-End Encrypted"),

        # ── Appointment card ───────────────────────────────────
        "appointment_card":     (AppiumBy.ACCESSIBILITY_ID, "Cardiology Visit"),
        "appointment_time":     (AppiumBy.ACCESSIBILITY_ID, "10:00 AM"),
        "appointment_badge":    (AppiumBy.ACCESSIBILITY_ID, "TOMORROW"),

        # ── Lab results card ───────────────────────────────────
        "lab_results_card":     (AppiumBy.ACCESSIBILITY_ID, "Blood test results available"),
        "lab_results_badge":    (AppiumBy.ACCESSIBILITY_ID, "NEW"),
        "view_report_link":     (AppiumBy.ACCESSIBILITY_ID, "View Report"),

        # ── Vitals grid ────────────────────────────────────────
        "heart_rate_label":     (AppiumBy.ACCESSIBILITY_ID, "Heart Rate"),
        "heart_rate_value":     (AppiumBy.ACCESSIBILITY_ID, "72"),
        "sleep_label":          (AppiumBy.ACCESSIBILITY_ID, "Sleep"),
        "sleep_value":          (AppiumBy.ACCESSIBILITY_ID, "7.5"),

        # ── Bottom navigation ──────────────────────────────────
        "nav_home":             (AppiumBy.ACCESSIBILITY_ID, "home"),
        "nav_appointments":     (AppiumBy.ACCESSIBILITY_ID, "appointments"),
        "nav_prescriptions":    (AppiumBy.ACCESSIBILITY_ID, "prescriptions"),
        "nav_profile":          (AppiumBy.ACCESSIBILITY_ID, "profile"),

        # ── Android XPath fallbacks ────────────────────────────
        "header_title_android":     (AppiumBy.XPATH, '//*[@text="Health Portal"]'),
        "appointment_card_android": (AppiumBy.XPATH, '//*[@text="Cardiology Visit"]'),
        "lab_results_android":      (AppiumBy.XPATH, '//*[@text="Blood test results available"]'),
        "view_report_android":      (AppiumBy.XPATH, '//*[@text="View Report" and @clickable="true"]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "header_title_ios":     (AppiumBy.IOS_PREDICATE, "label == 'Health Portal' AND elementType == 'StaticText'"),
        "appointment_card_ios": (AppiumBy.IOS_PREDICATE, "label == 'Cardiology Visit'"),
        "view_report_ios":      (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'View Report'`]"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("header_title")

    def get_welcome_text(self) -> str:
        return self.get_text("welcome_sub")

    def tap_appointment_card(self):
        self.tap("appointment_card")

    def tap_lab_results_card(self):
        self.tap("lab_results_card")

    def tap_view_report(self):
        self.tap("view_report_link")

    def tap_notifications(self):
        self.tap("notifications_btn")

    # ── Bottom nav ─────────────────────────────────────────────
    def go_to_appointments(self):
        self.tap("nav_appointments")

    def go_to_prescriptions(self):
        self.tap("nav_prescriptions")

    def go_to_profile(self):
        self.tap("nav_profile")

    def go_to_home(self):
        self.tap("nav_home")