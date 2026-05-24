"""
mobile/pages/profile_page.py
Page objects for the Patient Portal Profile and Profile Edit screens.
Sources: app/profile.tsx, app/profile-edit.tsx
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


class ProfilePage(MobileBasePage):
    """
    Profile screen UI elements (app/profile.tsx):
      - Top bar: back button, "Profile" title, "Edit" button
      - Avatar circle (initials)
      - Display name, email
      - Trust badge: "End-to-End Encrypted"
      - Info card rows: First Name, Last Name, Date of Birth, Phone, Email (locked)
      - Preferences: Notification Settings, Security & Privacy
      - Sign Out button
      - Bottom navigation bar
    """

    LOCATORS = {
        # ── Top bar ────────────────────────────────────────────
        "back_btn":             (AppiumBy.ACCESSIBILITY_ID, "arrow-back"),
        "page_title":           (AppiumBy.ACCESSIBILITY_ID, "Profile"),
        "edit_btn":             (AppiumBy.ACCESSIBILITY_ID, "Edit"),

        # ── Trust badge ────────────────────────────────────────
        "trust_badge":          (AppiumBy.ACCESSIBILITY_ID, "End-to-End Encrypted"),

        # ── Info card field labels ─────────────────────────────
        "field_first_name":     (AppiumBy.ACCESSIBILITY_ID, "First Name"),
        "field_last_name":      (AppiumBy.ACCESSIBILITY_ID, "Last Name"),
        "field_dob":            (AppiumBy.ACCESSIBILITY_ID, "Date of Birth"),
        "field_phone":          (AppiumBy.ACCESSIBILITY_ID, "Phone"),
        "field_email":          (AppiumBy.ACCESSIBILITY_ID, "Email"),

        # ── Preferences ────────────────────────────────────────
        "notification_settings":(AppiumBy.ACCESSIBILITY_ID, "Notification Settings"),
        "security_privacy":     (AppiumBy.ACCESSIBILITY_ID, "Security & Privacy"),

        # ── Sign out ───────────────────────────────────────────
        "sign_out_btn":         (AppiumBy.ACCESSIBILITY_ID, "Sign Out"),

        # ── Bottom navigation ──────────────────────────────────
        "nav_home":             (AppiumBy.ACCESSIBILITY_ID, "home"),
        "nav_appointments":     (AppiumBy.ACCESSIBILITY_ID, "appointments"),
        "nav_prescriptions":    (AppiumBy.ACCESSIBILITY_ID, "prescriptions"),
        "nav_profile":          (AppiumBy.ACCESSIBILITY_ID, "profile"),

        # ── Android XPath fallbacks ────────────────────────────
        "edit_btn_android":     (AppiumBy.XPATH, '//*[@text="Edit" and @clickable="true"]'),
        "sign_out_android":     (AppiumBy.XPATH, '//*[@text="Sign Out" and @clickable="true"]'),
        "field_first_name_android": (AppiumBy.XPATH, '//*[@text="First Name"]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "edit_btn_ios":         (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Edit'`]"),
        "sign_out_ios":         (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Sign Out'`]"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("page_title")

    def tap_edit(self):
        self.tap("edit_btn")

    def tap_back(self):
        self.tap("back_btn")

    def tap_sign_out(self):
        self.tap("sign_out_btn")

    def tap_notification_settings(self):
        self.tap("notification_settings")

    def tap_security_privacy(self):
        self.tap("security_privacy")

    def go_to_home(self):
        self.tap("nav_home")


class ProfileEditPage(MobileBasePage):
    """
    Profile Edit screen UI elements (app/profile-edit.tsx):
      - Top bar: "Cancel" button, "Profile" title, "Save" button
      - Avatar circle with camera icon
      - "Change profile photo" text
      - First Name, Last Name TextFields (editable)
      - Phone field with country code (+1) picker
      - Date of Birth (locked)
      - Email (locked)
      - Security card: "Secure Account" / HIPAA badge
      - Success toast: "Profile updated successfully."
    """

    LOCATORS = {
        # ── Top bar ────────────────────────────────────────────
        "cancel_btn":           (AppiumBy.ACCESSIBILITY_ID, "Cancel"),
        "page_title":           (AppiumBy.ACCESSIBILITY_ID, "Profile"),
        "save_btn":             (AppiumBy.ACCESSIBILITY_ID, "Save"),

        # ── Avatar ─────────────────────────────────────────────
        "change_photo_text":    (AppiumBy.ACCESSIBILITY_ID, "Change profile photo"),
        "camera_btn":           (AppiumBy.ACCESSIBILITY_ID, "photo-camera"),

        # ── Editable fields ────────────────────────────────────
        "first_name_input":     (AppiumBy.ACCESSIBILITY_ID, "First Name"),
        "last_name_input":      (AppiumBy.ACCESSIBILITY_ID, "Last Name"),
        "phone_input":          (AppiumBy.ACCESSIBILITY_ID, "Phone Number"),
        "country_code_btn":     (AppiumBy.ACCESSIBILITY_ID, "+1"),

        # ── Locked fields ──────────────────────────────────────
        "dob_locked":           (AppiumBy.ACCESSIBILITY_ID, "Date of Birth"),
        "dob_locked_hint":      (AppiumBy.ACCESSIBILITY_ID, "Date of birth cannot be changed."),
        "email_locked":         (AppiumBy.ACCESSIBILITY_ID, "Email Address"),
        "email_locked_hint":    (AppiumBy.ACCESSIBILITY_ID, "Email cannot be changed for security reasons."),

        # ── Security card ──────────────────────────────────────
        "security_title":       (AppiumBy.ACCESSIBILITY_ID, "Secure Account"),
        "security_body":        (AppiumBy.ACCESSIBILITY_ID, "Your personal data is encrypted and stored according to HIPAA standards."),

        # ── Success toast ──────────────────────────────────────
        "success_toast":        (AppiumBy.ACCESSIBILITY_ID, "Profile updated successfully."),

        # ── Android XPath fallbacks ────────────────────────────
        "save_btn_android":     (AppiumBy.XPATH, '//*[@text="Save" and @clickable="true"]'),
        "cancel_btn_android":   (AppiumBy.XPATH, '//*[@text="Cancel" and @clickable="true"]'),
        "first_name_android":   (AppiumBy.XPATH, '//android.widget.EditText[@hint="First Name"]'),
        "last_name_android":    (AppiumBy.XPATH, '//android.widget.EditText[@hint="Last Name"]'),
        "phone_android":        (AppiumBy.XPATH, '//android.widget.EditText[@hint="555-0123"]'),
        "success_toast_android":(AppiumBy.XPATH, '//*[@text="Profile updated successfully."]'),

        # ── iOS fallbacks ──────────────────────────────────────
        "save_btn_ios":         (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Save'`]"),
        "cancel_btn_ios":       (AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeButton[`label == 'Cancel'`]"),
        "first_name_ios":       (AppiumBy.IOS_PREDICATE, "label == 'First Name' AND elementType == 'TextField'"),
        "last_name_ios":        (AppiumBy.IOS_PREDICATE, "label == 'Last Name' AND elementType == 'TextField'"),
    } if HAS_APPIUM else {}

    def is_loaded(self) -> bool:
        return self.is_displayed("save_btn")

    def edit_first_name(self, value: str):
        self.type_text("first_name_input", value)

    def edit_last_name(self, value: str):
        self.type_text("last_name_input", value)

    def edit_phone(self, value: str):
        self.type_text("phone_input", value)

    def tap_save(self):
        self.tap("save_btn")

    def tap_cancel(self):
        self.tap("cancel_btn")

    def tap_change_photo(self):
        self.tap("camera_btn")

    def is_success_toast_shown(self) -> bool:
        return self.is_displayed("success_toast", timeout=3)

    def save_and_wait(self):
        self.tap_save()
        self.wait_for("success_toast", timeout=3)