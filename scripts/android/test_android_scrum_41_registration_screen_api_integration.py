"""
Test module for Jira Story SCRUM-41: Registration Screen API Integration.

This module validates the Android native Registration screen's integration with
the backend registration API. It exercises the negative path (invalid/empty
input handling), edge cases (boundary values for input fields), and the
positive smoke path (happy-path registration end-to-end).

Page objects are imported from the `pages` package and instantiated with the
shared `driver` fixture from `conftest.py`. All waits use WebDriverWait and
all gestures use the Appium W3C Actions API via the shared gestures helper.
"""

import os

import pytest
from appium.webdriver.common.appiumby import AppiumBy
from appium import webdriver  # noqa: F401
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from pages.web.registration_page import RegistrationPage
from pages.web.home_page import HomePage
from utils.gestures import tap, swipe, scroll_to_element
from utils.data_factory import (
    build_valid_registration_payload,
    build_invalid_registration_payload,
    build_boundary_registration_payload,
)


DEFAULT_TIMEOUT = 15


@pytest.fixture
def registration_page(driver):
    """Return a RegistrationPage rooted on the shared driver, navigated from Home."""
    home = HomePage(driver)
    home.open_registration()
    page = RegistrationPage(driver)
    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        EC.presence_of_element_located(
            (AppiumBy.ID, f"{os.environ.get('ANDROID_APP_PACKAGE', '')}:id/registrationRoot")
        )
    )
    return page


@pytest.fixture(autouse=True)
def _screenshot_on_failure(request, driver):
    """Capture a screenshot for any failing test in this module."""
    yield
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:
        screenshots_dir = os.path.join(os.getcwd(), "screenshots")
        os.makedirs(screenshots_dir, exist_ok=True)
        path = os.path.join(screenshots_dir, f"{request.node.name}.png")
        try:
            driver.get_screenshot_as_file(path)
        except Exception:
            pass


@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.self_heal
def test_registration_screen_api_integration_TC_SCRUM_41_001_negative_invalid_input_for_registration_screen_api_integration(
    driver, registration_page
):
    """
    test_id: TC_SCRUM-41_001
    jira_story: SCRUM-41 — Registration Screen API Integration
    expected_result: Appropriate validation error is shown; no data is corrupted.

    Preconditions: User is authenticated.
    """
    payload = build_invalid_registration_payload()

    # Step 1: Navigate to the feature (registration screen reached via fixture).
    assert registration_page.is_displayed(), "Registration screen failed to load"

    # Step 2: Submit invalid or empty data.
    registration_page.enter_email(payload["email"])           # malformed email
    registration_page.enter_password(payload["password"])     # too short / empty
    registration_page.enter_confirm_password(payload["confirm_password"])
    tap(driver, registration_page.submit_button)

    # Step 3: Observe the system response — wait for an inline validation error.
    error_locator = (
        AppiumBy.ANDROID_UIAUTOMATOR,
        'new UiSelector().resourceIdMatches(".*:id/.*[Ee]rror.*")',
    )
    error_el = WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        EC.visibility_of_element_located(error_locator)
    )

    error_text = (error_el.text or "").strip()
    assert error_text, "Validation error element is visible but has no text"
    assert registration_page.is_displayed(), (
        "User was navigated away from registration despite invalid input"
    )
    assert not registration_page.is_success_banner_visible(), (
        "Success banner appeared for invalid input — data may be corrupted"
    )


@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.self_heal
def test_registration_screen_api_integration_TC_SCRUM_41_002_edge_case_boundary_values_for_registration_screen_api_integration(
    driver, registration_page
):
    """
    test_id: TC_SCRUM-41_002
    jira_story: SCRUM-41 — Registration Screen API Integration
    expected_result: System handles the boundary value gracefully without errors.

    Preconditions: User is authenticated.
    """
    payload = build_boundary_registration_payload()

    # Step 1: Navigate to the feature (handled by fixture).
    assert registration_page.is_displayed(), "Registration screen failed to load"

    # Step 2: Enter a boundary or extreme value (max-length email/password,
    # min-length username, unicode display name).
    registration_page.enter_email(payload["email"])
    registration_page.enter_username(payload["username"])
    registration_page.enter_display_name(payload["display_name"])
    registration_page.enter_password(payload["password"])
    registration_page.enter_confirm_password(payload["confirm_password"])

    # Long forms can push the submit button below the fold on small devices.
    scroll_to_element(driver, registration_page.submit_button_locator)

    # Step 3: Submit and verify behaviour — the app must not crash and must
    # render either the success state or a deterministic validation message.
    tap(driver, registration_page.submit_button)

    outcome_locator = (
        AppiumBy.ANDROID_UIAUTOMATOR,
        'new UiSelector().resourceIdMatches(".*:id/(successBanner|inlineError)")',
    )
    outcome_el = WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        EC.visibility_of_element_located(outcome_locator)
    )

    resource_id = outcome_el.get_attribute("resource-id") or ""
    assert resource_id.endswith(("successBanner", "inlineError")), (
        f"Unexpected outcome element: {resource_id}"
    )
    assert not registration_page.is_crash_dialog_visible(), (
        "ANR / crash dialog appeared for boundary input"
    )


@pytest.mark.smoke
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.self_heal
def test_registration_screen_api_integration_TC_SCRUM_41_003_smoke_primary_flow_for_registration_screen_api_integration(
    driver, registration_page
):
    """
    test_id: TC_SCRUM-41_003
    jira_story: SCRUM-41 — Registration Screen API Integration
    expected_result: Core functionality works end-to-end.

    Preconditions: User is authenticated.
    """
    payload = build_valid_registration_payload()

    # Step 1: Navigate to the feature (handled by fixture).
    assert registration_page.is_displayed(), "Registration screen failed to load"

    # Step 2: Complete the primary happy-path flow.
    registration_page.enter_email(payload["email"])
    registration_page.enter_username(payload["username"])
    registration_page.enter_display_name(payload["display_name"])
    registration_page.enter_password(payload["password"])
    registration_page.enter_confirm_password(payload["confirm_password"])
    registration_page.accept_terms()

    # Dismiss the soft keyboard if present so the submit button is hittable.
    if driver.is_keyboard_shown():
        swipe(driver, direction="up", percent=0.3)

    tap(driver, registration_page.submit_button)

    # Step 3: Confirm the success state — wait for the post-registration
    # welcome screen to appear and verify the registered email is echoed back.
    welcome_locator = (AppiumBy.ACCESSIBILITY_ID, "WelcomeScreen")
    welcome_el = WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        EC.visibility_of_element_located(welcome_locator)
    )
    assert welcome_el.is_displayed(), "Welcome screen did not render after registration"

    email_echo = driver.find_element(
        AppiumBy.ID,
        f"{os.environ.get('ANDROID_APP_PACKAGE', '')}:id/welcomeUserEmail",
    )
    assert email_echo.text.strip().lower() == payload["email"].lower(), (
        f"Welcome screen echoed wrong email: {email_echo.text!r} != {payload['email']!r}"
    )