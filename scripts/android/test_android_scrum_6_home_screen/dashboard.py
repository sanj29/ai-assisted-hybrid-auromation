"""
SCRUM-6 — Home Screen/Dashboard

Automated Android-native test suite covering the Home Screen / Dashboard
feature. Validates the primary smoke flow, input validation on negative
input, and behaviour under boundary / extreme values.

Preconditions for every test in this module:
    - User is authenticated (handled by the `authenticated_driver` fixture).
    - Appium 2.x server is reachable at APPIUM_URL.
    - Target Android device / emulator is online and matches the
      ANDROID_* capabilities defined in conftest.py.
"""

import os
import pytest
from appium import webdriver
from appium.webdriver.common.appiumby import AppiumBy
from appium.webdriver.common.actions import interaction
from appium.webdriver.common.actions.action_builder import ActionBuilder
from appium.webdriver.common.actions.pointer_input import PointerInput
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException

from pages.web.home_page import HomePage


DEFAULT_TIMEOUT = 15
SCREENSHOT_DIR = os.getenv("SCREENSHOT_DIR", "reports/android_screenshots")


# ──────────────────────────────────────────────────────────────────────
# Local fixture: capture a screenshot on test failure
# ──────────────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def screenshot_on_failure(request, authenticated_driver):
    """Save a PNG screenshot under SCREENSHOT_DIR when a test fails."""
    yield
    if request.node.rep_call.failed if hasattr(request.node, "rep_call") else False:
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        path = os.path.join(SCREENSHOT_DIR, f"{request.node.name}.png")
        try:
            authenticated_driver.get_screenshot_as_file(path)
        except WebDriverException:
            pass


# ──────────────────────────────────────────────────────────────────────
# W3C Actions helpers (tap / swipe) — Appium 2.x compliant
# ──────────────────────────────────────────────────────────────────────
def _tap(driver, x: int, y: int) -> None:
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    actions = ActionBuilder(driver, mouse=finger)
    actions.pointer_action.move_to_location(x, y).pointer_down().pause(0.1).pointer_up()
    actions.perform()


def _swipe(driver, start_x: int, start_y: int, end_x: int, end_y: int, duration_ms: int = 600) -> None:
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    actions = ActionBuilder(driver, mouse=finger)
    actions.pointer_action.move_to_location(start_x, start_y)
    actions.pointer_action.pointer_down()
    actions.pointer_action.pause(duration_ms / 1000)
    actions.pointer_action.move_to_location(end_x, end_y)
    actions.pointer_action.pointer_up()
    actions.perform()


# ──────────────────────────────────────────────────────────────────────
# TC_SCRUM-6_003 — Smoke: primary happy-path flow
# ──────────────────────────────────────────────────────────────────────
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.smoke
@pytest.mark.self_heal
def test_home_screen_dashboard_TC_SCRUM_6_003_smoke_primary_flow_for_home_screen_dashboard(
    authenticated_driver,
):
    """
    test_id:         TC_SCRUM-6_003
    jira_story:      SCRUM-6
    expected_result: Core functionality works end-to-end — the dashboard
                     loads, key widgets are visible, and the primary
                     action completes without errors.
    """
    home = HomePage(authenticated_driver)
    wait = WebDriverWait(authenticated_driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature (Home / Dashboard root)
    home.open()
    wait.until(EC.visibility_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, "home-dashboard-screen")
    ))

    # Step 2: Complete the primary happy-path flow
    #   - Confirm the welcome banner rendered
    #   - Trigger the dashboard's primary CTA
    assert home.is_welcome_banner_visible(), "Welcome banner not rendered on dashboard"
    home.tap_primary_cta()

    # Step 3: Confirm the success state
    success_locator = (AppiumBy.ID, f"{os.getenv('ANDROID_APP_PACKAGE', '')}:id/successState")
    success_el = wait.until(EC.visibility_of_element_located(success_locator))
    assert success_el.is_displayed(), "Dashboard primary flow did not reach success state"
    assert home.get_dashboard_title() != "", "Dashboard title is empty after primary flow"


# ──────────────────────────────────────────────────────────────────────
# TC_SCRUM-6_001 — Negative: invalid / empty input
# ──────────────────────────────────────────────────────────────────────
@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.validation
@pytest.mark.self_heal
def test_home_screen_dashboard_TC_SCRUM_6_001_negative_invalid_input_for_home_screen_dashboard(
    authenticated_driver,
):
    """
    test_id:         TC_SCRUM-6_001
    jira_story:      SCRUM-6
    expected_result: An appropriate validation error is shown and no
                     persisted dashboard data is corrupted by the
                     invalid input.
    """
    home = HomePage(authenticated_driver)
    wait = WebDriverWait(authenticated_driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature
    home.open()
    wait.until(EC.visibility_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, "home-dashboard-screen")
    ))
    baseline_title = home.get_dashboard_title()

    # Step 2: Submit invalid or empty data via the dashboard search/input
    home.open_search_input()
    home.enter_search_query("")            # empty input
    home.submit_search()

    # Step 3: Observe the system response — error must be visible
    error_locator = (
        AppiumBy.ANDROID_UIAUTOMATOR,
        'new UiSelector().resourceIdMatches(".*:id/inputError")',
    )
    try:
        error_el = wait.until(EC.visibility_of_element_located(error_locator))
    except TimeoutException as exc:
        pytest.fail(f"Validation error was not displayed for invalid input: {exc}")

    error_text = (error_el.text or "").strip()
    assert error_text, "Validation error element is present but has no message text"
    assert home.is_displayed_on_dashboard(), "User was unexpectedly navigated away from dashboard"

    # No data corruption — dashboard title (a stable, persisted field)
    # must be unchanged after the rejected submission.
    assert home.get_dashboard_title() == baseline_title, \
        "Dashboard data appears to have been mutated by invalid input"


# ──────────────────────────────────────────────────────────────────────
# TC_SCRUM-6_002 — Edge case: boundary / extreme values
# ──────────────────────────────────────────────────────────────────────
@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.boundary
@pytest.mark.self_heal
def test_home_screen_dashboard_TC_SCRUM_6_002_edge_case_boundary_values_for_home_screen_dashboard(
    authenticated_driver,
):
    """
    test_id:         TC_SCRUM-6_002
    jira_story:      SCRUM-6
    expected_result: The Home Screen / Dashboard handles boundary values
                     gracefully — the app does not crash, the UI remains
                     responsive, and either accepts the value or shows a
                     clean validation error.
    """
    home = HomePage(authenticated_driver)
    wait = WebDriverWait(authenticated_driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature
    home.open()
    wait.until(EC.visibility_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, "home-dashboard-screen")
    ))

    # Step 2: Enter a boundary / extreme value
    boundary_value = "A" * 256  # max-length boundary for typical text inputs
    home.open_search_input()
    home.enter_search_query(boundary_value)

    # Exercise scroll gesture to ensure long-content layout still works
    size = authenticated_driver.get_window_size()
    cx = size["width"] // 2
    _swipe(
        authenticated_driver,
        start_x=cx, start_y=int(size["height"] * 0.8),
        end_x=cx,   end_y=int(size["height"] * 0.2),
        duration_ms=500,
    )

    # Step 3: Submit and verify behaviour
    home.submit_search()

    accepted_locator = (AppiumBy.ACCESSIBILITY_ID, "search-results-list")
    rejected_locator = (
        AppiumBy.ANDROID_UIAUTOMATOR,
        'new UiSelector().resourceIdMatches(".*:id/inputError")',
    )

    end_state = wait.until(
        EC.any_of(
            EC.visibility_of_element_located(accepted_locator),
            EC.visibility_of_element_located(rejected_locator),
        )
    )
    assert end_state is not None, "App did not respond to boundary value submission"

    # App must still be on the dashboard / a child of it (no crash, no foreign activity)
    current_pkg = authenticated_driver.current_package
    expected_pkg = os.getenv("ANDROID_APP_PACKAGE", current_pkg)
    assert current_pkg == expected_pkg, (
        f"App crashed or backgrounded after boundary input "
        f"(current_package={current_pkg!r}, expected={expected_pkg!r})"
    )
    assert home.is_displayed_on_dashboard(), \
        "Dashboard is no longer displayed after submitting boundary value"