"""iOS screen object for the User Profile screen (profile.tsx / profile-edit.tsx).

Reflects the real screen as built today:
  View mode: top "Profile" StaticText, "Edit" button top-right, avatar with
  initials, name + email, then a card with First Name / Last Name /
  Date of Birth / Phone / Email rows, then a PREFERENCES section with
  Notification Settings / Security & Privacy.

  Edit mode (assumed): Save + Cancel buttons replace Edit; First Name /
  Last Name / Phone / Email become editable TextFields with the same labels.
"""
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


# Field labels as rendered in the UI. Used for both the row label StaticText
# and the editable TextField (RN sets accessibilityLabel from the prop).
FIELD_LABELS = {
    "first_name":    "First Name",
    "last_name":     "Last Name",
    "email":         "Email",
    "phone":         "Phone",
    "date_of_birth": "Date of Birth",
}


class UserProfileScreen:
    LOCATORS = {
        # ── Header / mode markers ──────────────────────────────────────────
        # Top-of-screen "Profile" page title (StaticText). The bottom tab is a
        # Button with name=", Profile", so matching StaticText with exact name
        # "Profile" uniquely picks the header.
        "header":            (AppiumBy.IOS_CLASS_CHAIN,
                              '**/XCUIElementTypeStaticText[`name == "Profile"`]'),
        # "Edit" at the top-right is a Pressable; on iOS RN may render it as
        # Button or StaticText/Other depending on accessibilityRole. Match by
        # name/label regardless of element type.
        "edit_profile_btn":  (AppiumBy.IOS_PREDICATE,
                              'name == "Edit" OR label == "Edit"'),
        # Save/Cancel are rendered as coloured text (Pressables), not
        # XCUIElementTypeButton — match by name regardless of element type.
        "save_btn":          (AppiumBy.IOS_PREDICATE,
                              'name == "Save" OR name == "Save Changes" OR label == "Save"'),
        "cancel_btn":        (AppiumBy.IOS_PREDICATE,
                              'name == "Cancel" OR label == "Cancel"'),

        # ── Editable TextFields (active in edit mode). Same labels as the
        #     view-mode rows. SecureTextField not used for these.
        "first_name":        (AppiumBy.IOS_CLASS_CHAIN,
                              '**/XCUIElementTypeTextField[`name == "First Name"`]'),
        "last_name":         (AppiumBy.IOS_CLASS_CHAIN,
                              '**/XCUIElementTypeTextField[`name == "Last Name"`]'),
        "email":             (AppiumBy.IOS_CLASS_CHAIN,
                              '**/XCUIElementTypeTextField[`name == "Email"`]'),
        "phone":             (AppiumBy.IOS_CLASS_CHAIN,
                              '**/XCUIElementTypeTextField[`name == "Phone Number" OR name == "Phone"`]'),

        # ── Feedback ───────────────────────────────────────────────────────
        # Best-effort guesses; replaced if the app exposes specific
        # accessibilityLabel/testID later.
        "save_success":      (AppiumBy.IOS_PREDICATE,
                              'label CONTAINS "saved" OR label CONTAINS "Profile updated"'),
        "validation_error":  (AppiumBy.IOS_PREDICATE,
                              'type == "XCUIElementTypeStaticText" AND '
                              '(label CONTAINS "required" OR label CONTAINS "invalid" '
                              'OR label CONTAINS "must")'),
    }

    def __init__(self, driver):
        self.driver = driver
        self._wait = WebDriverWait(driver, 15)

    # ── helpers ────────────────────────────────────────────────────────────

    def _el(self, key, timeout: int = 15):
        by, value = self.LOCATORS[key]
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by, value))
        )

    def _present(self, key, timeout: int = 3) -> bool:
        by, value = self.LOCATORS[key]
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((by, value))
            )
            return True
        except TimeoutException:
            return False

    def _fill(self, key: str, text: str):
        """Reliable iOS typing — same pattern as LoginScreen._fill."""
        field = self._el(key)
        try:
            field.click()
        except Exception:
            pass
        try:
            field.clear()
        except Exception:
            pass
        # This XCUITest driver only supports send_keys; chunk char-by-char
        # with sleeps so iOS has time to switch keyboard layers for chars on
        # secondary layers (_, @, !, $).
        import time
        for ch in text:
            field.send_keys(ch)
            time.sleep(0.08)
        # Verify-and-retry once if iOS still dropped anything.
        if (field.get_attribute("value") or "") != text:
            try:
                field.clear()
            except Exception:
                pass
            time.sleep(0.2)
            for ch in text:
                field.send_keys(ch)
                time.sleep(0.08)

    # ── state predicates ───────────────────────────────────────────────────

    def is_loaded(self) -> bool:
        return self._present("header", timeout=10)

    def is_edit_mode_active(self) -> bool:
        """Edit mode is active when the Save button is visible."""
        return self._present("save_btn", timeout=3)

    def is_save_success_toast_displayed(self) -> bool:
        return self._present("save_success", timeout=2)

    def is_validation_error_displayed(self) -> bool:
        return self._present("validation_error", timeout=2)

    # ── view-mode read ─────────────────────────────────────────────────────

    def get_displayed_profile(self) -> dict:
        """Return current profile values shown on the screen as a dict.

        Reads the StaticText that renders the value for each labelled row.
        Returns "" for any field that can't be located.
        """
        result = {}
        for key, label in FIELD_LABELS.items():
            result[key] = self._read_field_value(label)
        return result

    def _read_field_value(self, label: str) -> str:
        """Find the value StaticText sitting next to a labelled row.

        In view mode each row is a Label StaticText + Value StaticText. The
        value StaticText typically lives in the same parent cell; we find any
        StaticText whose name isn't the label itself within the same row.
        """
        # Try the editable TextField first (in case we're in edit mode).
        try:
            by, value = self.LOCATORS.get(label.lower().replace(" ", "_"),
                                          (None, None))
            if by:
                els = self.driver.find_elements(by, value)
                if els:
                    return els[0].get_attribute("value") or ""
        except Exception:
            pass
        # View mode fallback: locate StaticText with the value adjacent to the
        # row label. The simplest reliable signal is "the StaticText that
        # follows the label one in display order and is not the label itself".
        # Use IOS_PREDICATE to grab all StaticTexts and post-filter.
        try:
            els = self.driver.find_elements(
                AppiumBy.IOS_CLASS_CHAIN,
                '**/XCUIElementTypeStaticText',
            )
            seen_label = False
            for el in els:
                name = (el.get_attribute("name") or "").strip()
                if not seen_label:
                    if name == label:
                        seen_label = True
                    continue
                if name and name != label:
                    return name
        except Exception:
            pass
        return ""

    # ── actions ────────────────────────────────────────────────────────────

    def tap_edit_profile(self):
        self._el("edit_profile_btn").click()

    def tap_save(self):
        self._el("save_btn").click()

    def tap_cancel(self):
        self._el("cancel_btn").click()

    def set_first_name(self, text: str):
        self._fill("first_name", text)

    def set_last_name(self, text: str):
        self._fill("last_name", text)

    def set_email(self, text: str):
        self._fill("email", text)

    def set_phone(self, text: str):
        self._fill("phone", text)
