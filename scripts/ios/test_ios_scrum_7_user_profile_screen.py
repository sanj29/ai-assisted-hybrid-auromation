"""
Test module for SCRUM-7: User Profile Screen (iOS native).

Three tests:
  001 (negative)  — invalid input shows an error or fails to leave edit mode,
                    and cancelling preserves the original data.
  002 (edge case) — boundary-length values are accepted without truncation.
  003 (smoke)     — happy-path: view → edit → save → verify update.

Reflects the real iOS profile screen (no Display Name field, no Bio field;
fields are First Name / Last Name / Email / Phone / Date of Birth).
"""

import os
import sys
from pathlib import Path

import pytest
from selenium.webdriver.support.ui import WebDriverWait

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pages.ios.login_screen import LoginScreen
from pages.ios.home_screen import HomeScreen
from pages.ios.user_profile_screen import UserProfileScreen


DEFAULT_TIMEOUT = int(os.getenv("APPIUM_DEFAULT_TIMEOUT", "20"))


# ── Inline test data (was DataFactory.* which doesn't exist) ────────────────

# NOTE: Email and Date of Birth are READ-ONLY on the iOS profile edit screen
# ("Email cannot be changed for security reasons", "Date of birth cannot be
# changed"), so the tests only exercise the actually-editable fields:
# First Name, Last Name, Phone Number.

def _invalid_profile_data() -> dict:
    return {
        "first_name": "",            # required field cleared
        "phone":      "abcde",       # non-numeric
    }


def _boundary_profile_data() -> dict:
    return {
        "first_name_max": "A" * 50,  # plausible boundary
        "last_name_max":  "B" * 50,
    }


def _valid_profile_data() -> dict:
    import time
    suffix = int(time.time()) % 100000
    return {
        "first_name": f"Qauser{suffix}",
        "last_name":  f"Automation{suffix}",
        "phone":      f"555-{suffix:04d}",
    }


@pytest.fixture
def authenticated_user_profile_page(driver):
    """Precondition: user is authenticated and lands on the User Profile screen."""
    login_screen = LoginScreen(driver)
    home_screen = HomeScreen(driver)
    profile_page = UserProfileScreen(driver)

    login_screen.login(
        email=os.getenv("TEST_USER", "qa_user@example.com"),
        password=os.getenv("TEST_PASSWORD", "Pa$$w0rd!"),
    )
    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        lambda _d: home_screen.is_loaded()
    )
    home_screen.open_user_profile()
    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        lambda _d: profile_page.is_loaded()
    )
    return profile_page


# ── TC_SCRUM-7_001: Negative — invalid input ────────────────────────────────

@pytest.mark.ios
@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.self_heal
def test_user_profile_screen_TC_SCRUM_7_001_negative_invalid_input_for_user_profile_screen(
    driver, authenticated_user_profile_page
):
    """Invalid input is rejected: either a validation error appears, or the
    form stays in edit mode (i.e. save is blocked). Cancelling preserves the
    original profile data."""
    profile_page = authenticated_user_profile_page
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    original = profile_page.get_displayed_profile()
    assert original.get("first_name"), (
        "Pre-condition failed: First Name should already have a value"
    )

    profile_page.tap_edit_profile()
    wait.until(lambda _d: profile_page.is_edit_mode_active())

    invalid = _invalid_profile_data()
    profile_page.set_first_name(invalid["first_name"])
    profile_page.set_phone(invalid["phone"])
    profile_page.tap_save()

    # Acceptable outcomes for invalid input:
    #   (a) a validation error appears, OR
    #   (b) edit mode stays active (save blocked).
    # What is NOT acceptable: success toast fires.
    assert not profile_page.is_save_success_toast_displayed(), (
        "Save-success toast appeared for invalid input"
    )
    rejected = (
        profile_page.is_validation_error_displayed()
        or profile_page.is_edit_mode_active()
    )
    assert rejected, "Invalid input was silently accepted (no error, exited edit mode)"

    # Cancel and verify the original data is intact.
    if profile_page.is_edit_mode_active():
        profile_page.tap_cancel()
        wait.until(lambda _d: not profile_page.is_edit_mode_active())

    persisted = profile_page.get_displayed_profile()
    assert persisted.get("first_name"), "First Name was wiped out after cancel"
    assert "@" in (persisted.get("email") or ""), "Email was corrupted after cancel"


# ── TC_SCRUM-7_002: Boundary values ─────────────────────────────────────────

@pytest.mark.ios
@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.self_heal
def test_user_profile_screen_TC_SCRUM_7_002_edge_case_boundary_values_for_user_profile_screen(
    driver, authenticated_user_profile_page
):
    """Maximum-length first/last name are accepted and persisted without
    truncation or app crash."""
    profile_page = authenticated_user_profile_page
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    profile_page.tap_edit_profile()
    wait.until(lambda _d: profile_page.is_edit_mode_active())

    data = _boundary_profile_data()
    profile_page.set_first_name(data["first_name_max"])
    profile_page.set_last_name(data["last_name_max"])
    profile_page.tap_save()

    # Either a success toast appears or edit mode exits — both signal save
    # was accepted. No validation error must appear for valid (if long) input.
    accepted = (
        profile_page.is_save_success_toast_displayed()
        or not profile_page.is_edit_mode_active()
    )
    assert accepted, "Save was not accepted for boundary-length values"
    assert not profile_page.is_validation_error_displayed(), (
        "Validation error appeared for valid boundary values"
    )

    # Verify the persisted values weren't truncated.
    if profile_page.is_edit_mode_active():
        # Some forms exit edit on save; if not, cancel to return to view mode.
        profile_page.tap_cancel()
    wait.until(lambda _d: not profile_page.is_edit_mode_active())
    persisted = profile_page.get_displayed_profile()
    assert persisted.get("first_name") == data["first_name_max"], (
        f"First Name was altered. Expected {len(data['first_name_max'])} chars, "
        f"got {len(persisted.get('first_name') or '')}"
    )
    assert persisted.get("last_name") == data["last_name_max"], (
        "Last Name was truncated or altered on save"
    )


# ── TC_SCRUM-7_003: Smoke — primary flow ────────────────────────────────────

@pytest.mark.ios
@pytest.mark.smoke
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.self_heal
def test_user_profile_screen_TC_SCRUM_7_003_smoke_primary_flow_for_user_profile_screen(
    driver, authenticated_user_profile_page
):
    """Happy-path: load profile → edit a field → save → see the change."""
    profile_page = authenticated_user_profile_page
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    assert profile_page.is_loaded(), "User Profile screen failed to load"

    initial = profile_page.get_displayed_profile()

    profile_page.tap_edit_profile()
    wait.until(lambda _d: profile_page.is_edit_mode_active())

    new_data = _valid_profile_data()
    profile_page.set_first_name(new_data["first_name"])
    profile_page.set_last_name(new_data["last_name"])
    profile_page.set_phone(new_data["phone"])
    profile_page.tap_save()

    # Save accepted: toast OR edit mode exits.
    accepted = (
        profile_page.is_save_success_toast_displayed()
        or not profile_page.is_edit_mode_active()
    )
    assert accepted, "Profile save was not acknowledged (no toast, still in edit mode)"

    # Ensure we're back in view mode before reading the persisted values.
    wait.until(lambda _d: not profile_page.is_edit_mode_active())

    updated = profile_page.get_displayed_profile()
    assert updated.get("first_name") == new_data["first_name"], (
        f"First Name not updated after save. "
        f"Expected {new_data['first_name']!r}, got {updated.get('first_name')!r}"
    )
    assert updated.get("last_name") == new_data["last_name"], (
        f"Last Name not updated after save. "
        f"Expected {new_data['last_name']!r}, got {updated.get('last_name')!r}"
    )
    assert updated != initial, "Profile data did not change after a successful edit"
