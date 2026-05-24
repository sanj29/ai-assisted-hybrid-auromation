"""
Test module for Jira Story SCRUM-43 — User Detail API Integration.

This module contains automated Appium 2.x (Python) tests that exercise the
Android native User Detail screen which integrates with the User Detail API.
The suite covers:
  * Smoke / happy-path: the primary end-to-end flow
  * Negative: invalid / empty input rejection
  * Edge case: boundary value handling (max-length name, extreme age)

Page Object classes are imported from `pages/`; locators and low-level
interactions live there.
"""

import os
import pytest
from appium import webdriver  # noqa: F401  (re-exported for fixture typing)
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.common.actions import interaction
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from pages.android.user_detail_page import UserDetailPage


DEFAULT_TIMEOUT = 15
SCREENSHOT_DIR = os.getenv("SCREENSHOT_DIR", "reports/android_screenshots")
USER_DETAIL_SCREEN = (AppiumBy.ACCESSIBILITY_ID, "user-detail-screen")
VALIDATION_ERROR = (AppiumBy.ID, "com.example.myapp:id/validationError")
GENERIC_ERROR = (AppiumBy.ID, "com.example.myapp:id/genericError")
SUCCESS_BANNER = (AppiumBy.ACCESSIBILITY_ID, "user-detail-saved")


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    setattr(item, f"rep_{call.when}", outcome.get_result())


@pytest.fixture(autouse=True)
def _screenshot_on_failure(request, driver):
    """Capture a screenshot whenever a test fails."""
    yield
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call is not None and rep_call.failed:
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        path = os.path.join(SCREENSHOT_DIR, f"{request.node.name}.png")
        try:
            driver.get_screenshot_as_file(path)
        except Exception:
            pass


def _w3c_tap(driver, x: int, y: int) -> None:
    """Perform a W3C Actions tap at absolute screen coordinates."""
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    actions = ActionBuilder(driver, mouse=finger)
    actions.pointer_action.move_to_location(x, y).pointer_down().pause(0.1).pointer_up()
    actions.perform()


def _w3c_swipe(driver, start_x: int, start_y: int,
               end_x: int, end_y: int, duration_ms: int = 600) -> None:
    """Perform a W3C Actions swipe from (start_x, start_y) to (end_x, end_y)."""
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    actions = ActionBuilder(driver, mouse=finger)
    actions.pointer_action.move_to_location(start_x, start_y)
    actions.pointer_action.pointer_down()
    actions.pointer_action.pause(duration_ms / 1000)
    actions.pointer_action.move_to_location(end_x, end_y)
    actions.pointer_action.pointer_up()
    actions.perform()


def _scroll_form_into_view(driver) -> None:
    """Scroll the visible form toward the top using W3C Actions."""
    size = driver.get_window_size()
    _w3c_swipe(
        driver,
        start_x=size["width"] // 2, start_y=int(size["height"] * 0.8),
        end_x=size["width"] // 2,   end_y=int(size["height"] * 0.3),
        duration_ms=500,
    )


# ─────────────────────────────────────────────────────────────
# TC_SCRUM-43_001 — Negative: invalid input
# ─────────────────────────────────────────────────────────────
@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.self_heal
def test_user_detail_api_integration_TC_SCRUM_43_001_negative_invalid_input_for_user_detail_api_integration(driver):
    """
    test_id:         TC_SCRUM-43_001
    jira_story:      SCRUM-43 — User Detail API Integration
    expected_result: Appropriate validation error is shown; no data is corrupted

    Precondition: User is authenticated (handled by `driver` fixture).
    """
    page = UserDetailPage(driver)
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature
    page.open_user_detail_screen()
    wait.until(EC.visibility_of_element_located(USER_DETAIL_SCREEN))

    # Step 2: Submit invalid or empty data
    page.clear_all_fields()
    page.enter_email("not-an-email")  # invalid format
    page.submit()

    # Step 3: Observe the system response
    error_element = wait.until(EC.visibility_of_element_located(VALIDATION_ERROR))
    error_text = (error_element.text or "").lower()

    assert error_element.is_displayed(), \
        "Validation error message is not displayed for invalid input"
    assert any(token in error_text for token in ("required", "invalid", "error")), \
        f"Unexpected validation error text: {error_text!r}"
    assert page.is_on_user_detail_screen(), \
        "User unexpectedly navigated away — data may have been persisted/corrupted"


# ─────────────────────────────────────────────────────────────
# TC_SCRUM-43_002 — Edge case: boundary values
# ─────────────────────────────────────────────────────────────
@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.self_heal
def test_user_detail_api_integration_TC_SCRUM_43_002_edge_case_boundary_values_for_user_detail_api_integration(driver):
    """
    test_id:         TC_SCRUM-43_002
    jira_story:      SCRUM-43 — User Detail API Integration
    expected_result: System handles the boundary value gracefully without errors

    Precondition: User is authenticated (handled by `driver` fixture).
    """
    page = UserDetailPage(driver)
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature
    page.open_user_detail_screen()
    wait.until(EC.visibility_of_element_located(USER_DETAIL_SCREEN))

    # Ensure the form fields are visible on small screens via W3C swipe
    _scroll_form_into_view(driver)

    # Step 2: Enter a boundary or extreme value
    boundary_name = "A" * 255          # typical VARCHAR(255) upper bound
    boundary_age = "120"               # realistic upper-age boundary
    boundary_email = ("e" * 64) + "@example.com"

    page.clear_all_fields()
    page.enter_full_name(boundary_name)
    page.enter_age(boundary_age)
    page.enter_email(boundary_email)

    # Step 3: Submit and verify behaviour
    page.submit()

    handled_gracefully = False
    try:
        wait.until(EC.visibility_of_element_located(SUCCESS_BANNER))
        handled_gracefully = True
    except TimeoutException:
        # Acceptable alternative: a readable, user-facing error (no crash)
        try:
            err = WebDriverWait(driver, 5).until(
                EC.visibility_of_element_located(GENERIC_ERROR)
            )
            handled_gracefully = bool((err.text or "").strip())
        except TimeoutException:
            handled_gracefully = False

    assert handled_gracefully, (
        "Boundary value was not handled gracefully — "
        "neither a success state nor a readable error message appeared"
    )
    assert page.is_app_responsive(), \
        "App became unresponsive after submitting boundary values"


# ─────────────────────────────────────────────────────────────
# TC_SCRUM-43_003 — Smoke: primary happy-path flow
# ─────────────────────────────────────────────────────────────
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.smoke
@pytest.mark.self_heal
def test_user_detail_api_integration_TC_SCRUM_43_003_smoke_primary_flow_for_user_detail_api_integration(driver):
    """
    test_id:         TC_SCRUM-43_003
    jira_story:      SCRUM-43 — User Detail API Integration
    expected_result: Core functionality works end-to-end

    Precondition: User is authenticated (handled by `driver` fixture).
    """
    page = UserDetailPage(driver)
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature
    page.open_user_detail_screen()
    wait.until(EC.visibility_of_element_located(USER_DETAIL_SCREEN))

    # Step 2: Complete the primary happy-path flow
    expected_name = "Jane Doe"
    expected_email = "jane.doe@example.com"
    expected_age = "32"

    page.clear_all_fields()
    page.enter_full_name(expected_name)
    page.enter_age(expected_age)
    page.enter_email(expected_email)
    page.submit()

    # Step 3: Confirm the success state
    success_element = wait.until(EC.visibility_of_element_located(SUCCESS_BANNER))
    assert success_element.is_displayed(), \
        "Success confirmation was not displayed after the primary flow"

    # Verify the API round-trip rendered the saved values back to the user
    displayed_name = page.get_displayed_name()
    displayed_email = page.get_displayed_email()
    assert displayed_name == expected_name, \
        f"Displayed name mismatch: expected {expected_name!r}, got {displayed_name!r}"
    assert displayed_email == expected_email, \
        f"Displayed email mismatch: expected {expected_email!r}, got {displayed_email!r}"