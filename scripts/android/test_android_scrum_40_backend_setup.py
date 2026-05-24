"""
mobile/scripts/test_android_backend_setup.py

Android native test suite — SCRUM-40: Backend Setup

This module covers the QA scenarios for the "Backend Setup" story on the
Android native client. The flow under test is reached after the user is
authenticated; tests then drive the Backend Setup screen through its primary
happy path, validation/negative path, and boundary/edge cases.

Page interactions are delegated to BackendSetupPage (Page Object Model).
Locators inside the page object are tagged for the self-healing layer so the
@pytest.mark.self_heal marker can repair drift at runtime.
"""

import os
import pytest
from appium import webdriver
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.common.actions.pointer_input import PointerInput
from selenium.webdriver.common.actions import interaction
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException

from mobile.driver_factory import MobileDriver
from mobile.pages.backend_setup_page import BackendSetupPage


STORY_ID = "SCRUM-40"
STORY_SUMMARY = "Backend Setup"
DEFAULT_TIMEOUT = 15


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — W3C Actions for device gestures
# ─────────────────────────────────────────────────────────────────────────────

def _w3c_tap(driver, x: int, y: int, duration_ms: int = 100) -> None:
    """Single-finger tap using W3C Actions API (Appium 2.x compliant)."""
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    actions = ActionBuilder(driver, mouse=finger)
    actions.pointer_action.move_to_location(x, y)
    actions.pointer_action.pointer_down()
    actions.pointer_action.pause(duration_ms / 1000.0)
    actions.pointer_action.pointer_up()
    actions.perform()


def _w3c_swipe(driver, start_x: int, start_y: int, end_x: int, end_y: int,
               duration_ms: int = 600) -> None:
    """Swipe gesture using W3C Actions API."""
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    actions = ActionBuilder(driver, mouse=finger)
    actions.pointer_action.move_to_location(start_x, start_y)
    actions.pointer_action.pointer_down()
    actions.pointer_action.pause(0.1)
    actions.pointer_action.move_to_location(end_x, end_y)
    actions.pointer_action.pause(duration_ms / 1000.0)
    actions.pointer_action.pointer_up()
    actions.perform()


def _scroll_into_view(driver, text: str):
    """Scroll the visible UiScrollable until an element with the given text is shown."""
    selector = (
        'new UiScrollable(new UiSelector().scrollable(true).instance(0))'
        f'.scrollIntoView(new UiSelector().textContains("{text}"))'
    )
    return driver.find_element(AppiumBy.ANDROID_UIAUTOMATOR, selector)


# ─────────────────────────────────────────────────────────────────────────────
# Fixture — screenshot on failure
# ─────────────────────────────────────────────────────────────────────────────

@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """Capture a screenshot whenever a test fails or errors during the call phase."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(autouse=True)
def _screenshot_on_failure(request, native_android_driver):
    """Save a PNG to ./reports/android_screenshots/<test_name>.png on failure."""
    yield
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call is not None and rep_call.failed:
        screenshots_dir = os.getenv("SCREENSHOT_DIR", "reports/android_screenshots")
        os.makedirs(screenshots_dir, exist_ok=True)
        path = os.path.join(screenshots_dir, f"{request.node.name}.png")
        try:
            native_android_driver.driver.get_screenshot_as_file(path)
        except WebDriverException:
            # Driver may already be torn down — silently skip.
            pass


# ─────────────────────────────────────────────────────────────────────────────
# TC_SCRUM-40_001 — Negative: invalid input for Backend Setup
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.android
@pytest.mark.native
@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.validation
@pytest.mark.self_heal
def test_backend_setup_TC_SCRUM_40_001_negative_invalid_input_for_backend_setup(
    native_android_driver: MobileDriver,
):
    """
    Test ID:         TC_SCRUM-40_001
    Jira Story:      SCRUM-40 (Backend Setup)
    Title:           Negative: invalid input for Backend Setup
    Preconditions:   User is authenticated
    Expected result: Appropriate validation error is shown; no data is corrupted.
    """
    driver = native_android_driver.driver
    page = BackendSetupPage(native_android_driver)
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the Backend Setup feature
    page.open()
    assert page.is_displayed("backend_setup_screen"), \
        "Backend Setup screen did not load after navigation"

    # Step 2: Submit invalid / empty data
    page.clear_field("server_url_field")
    page.type_text("server_url_field", "not-a-valid-url::///")
    page.clear_field("api_key_field")  # leave required api key empty
    page.tap("save_button")

    # Step 3: Observe the system response — validation error should appear
    error_locator = (AppiumBy.ID, "com.example.myapp:id/validation_error")
    try:
        error_el = wait.until(EC.visibility_of_element_located(error_locator))
    except TimeoutException:
        pytest.fail("Validation error was not displayed for invalid backend setup input")

    error_text = error_el.text or ""
    assert error_text.strip() != "", "Validation error element was empty"
    assert any(token in error_text.lower() for token in ("invalid", "required", "url", "key")), \
        f"Unexpected validation message: {error_text!r}"

    # Expected result: no data is corrupted — user must remain on the setup screen
    assert page.is_displayed("save_button"), \
        "User unexpectedly navigated away from Backend Setup after invalid submit"
    assert not page.is_displayed("setup_success_banner", timeout=2), \
        "Success state was shown despite invalid input — possible data corruption"


# ─────────────────────────────────────────────────────────────────────────────
# TC_SCRUM-40_002 — Edge case: boundary values for Backend Setup
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.android
@pytest.mark.native
@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.boundary
@pytest.mark.self_heal
def test_backend_setup_TC_SCRUM_40_002_edge_case_boundary_values_for_backend_setup(
    native_android_driver: MobileDriver,
):
    """
    Test ID:         TC_SCRUM-40_002
    Jira Story:      SCRUM-40 (Backend Setup)
    Title:           Edge case: boundary values for Backend Setup
    Preconditions:   User is authenticated
    Expected result: System handles the boundary value gracefully without errors.
    """
    driver = native_android_driver.driver
    page = BackendSetupPage(native_android_driver)
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the Backend Setup feature
    page.open()
    wait.until(EC.visibility_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, "backend-setup-screen")
    ))

    # Step 2: Enter a boundary / extreme value
    # Field accepts up to 2048 chars per spec — exercise the upper bound.
    boundary_url = "https://" + ("b" * 2040) + ".io"
    boundary_api_key = "k" * 256  # max-length API key

    page.clear_field("server_url_field")
    page.type_text("server_url_field", boundary_url)

    # Some devices need the keyboard dismissed before the next field is visible.
    try:
        driver.hide_keyboard()
    except WebDriverException:
        pass

    # Scroll so the API key field is on-screen, then enter the boundary value.
    _scroll_into_view(driver, "API Key")
    page.clear_field("api_key_field")
    page.type_text("api_key_field", boundary_api_key)

    # Step 3: Submit and verify behaviour
    # Tap save via W3C action on the button's screen coords as a gesture-level check.
    save_btn = wait.until(EC.element_to_be_clickable(
        (AppiumBy.ID, "com.example.myapp:id/save_button")
    ))
    rect = save_btn.rect
    _w3c_tap(driver, rect["x"] + rect["width"] // 2, rect["y"] + rect["height"] // 2)

    # Expected result: graceful handling — either accepted or shown a clear,
    # non-crashing message. The app must NOT crash and must NOT show a generic error.
    success_locator = (AppiumBy.ID, "com.example.myapp:id/setup_success_banner")
    info_locator = (AppiumBy.ID, "com.example.myapp:id/info_message")

    handled = False
    try:
        wait.until(EC.any_of(
            EC.visibility_of_element_located(success_locator),
            EC.visibility_of_element_located(info_locator),
        ))
        handled = True
    except TimeoutException:
        handled = False

    assert handled, "Boundary value was not handled gracefully (no success or info shown)"

    # The app process must still be in foreground (no crash).
    current_pkg = driver.current_package
    expected_pkg = os.environ.get("ANDROID_APP_PACKAGE", "com.example.myapp")
    assert current_pkg == expected_pkg, \
        f"App appears to have crashed/backgrounded — current package is {current_pkg!r}"


# ─────────────────────────────────────────────────────────────────────────────
# TC_SCRUM-40_003 — Smoke: primary flow for Backend Setup
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.android
@pytest.mark.native
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.smoke
@pytest.mark.happy_path
@pytest.mark.self_heal
def test_backend_setup_TC_SCRUM_40_003_smoke_primary_flow_for_backend_setup(
    native_android_driver: MobileDriver,
):
    """
    Test ID:         TC_SCRUM-40_003
    Jira Story:      SCRUM-40 (Backend Setup)
    Title:           Smoke: primary flow for Backend Setup
    Preconditions:   User is authenticated
    Expected result: Core functionality works end-to-end.
    """
    driver = native_android_driver.driver
    page = BackendSetupPage(native_android_driver)
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the Backend Setup feature
    page.open()
    assert page.is_displayed("backend_setup_screen"), \
        "Backend Setup screen failed to render"

    # Step 2: Complete the primary happy-path flow
    page.clear_field("server_url_field")
    page.type_text("server_url_field", "https://api.staging.example.com")

    page.clear_field("api_key_field")
    page.type_text("api_key_field", "valid-api-key-1234567890")

    # Toggle the "Use TLS" switch on if not already set
    if not page.is_toggled("use_tls_switch"):
        page.tap("use_tls_switch")

    # Some success banners live below the fold — swipe up to reveal save button.
    size = driver.get_window_size()
    start_x = size["width"] // 2
    _w3c_swipe(
        driver,
        start_x=start_x,
        start_y=int(size["height"] * 0.75),
        end_x=start_x,
        end_y=int(size["height"] * 0.30),
        duration_ms=500,
    )

    page.tap("save_button")

    # Step 3: Confirm the success state
    success_banner = (AppiumBy.ACCESSIBILITY_ID, "setup-success-banner")
    try:
        banner_el = wait.until(EC.visibility_of_element_located(success_banner))
    except TimeoutException:
        pytest.fail("Backend setup success banner did not appear within timeout")

    banner_text = banner_el.text or page.get_text("setup_success_banner")
    assert banner_text, "Success banner is empty"
    assert "success" in banner_text.lower() or "saved" in banner_text.lower(), \
        f"Unexpected success message: {banner_text!r}"

    # End-to-end check: configuration is persisted and reflected on the screen.
    persisted_url = page.get_text("server_url_field")
    assert persisted_url == "https://api.staging.example.com", \
        f"Saved server URL was not persisted correctly (got {persisted_url!r})"