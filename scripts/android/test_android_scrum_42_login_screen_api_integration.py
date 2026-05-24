"""
Test module for SCRUM-42: Login Screen API Integration.

This module contains automated UI tests for the Login Screen API Integration
story. Tests cover negative validation, boundary/edge cases, and the primary
happy-path smoke flow against the Android native application using Appium 2.x.

Jira Story: SCRUM-42
Story Summary: Login Screen API Integration
"""

import os
from datetime import datetime

import pytest
from appium import webdriver
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.actions import interaction
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput

from pages.web.login_page import LoginPage
from pages.web.home_page import HomePage
from utils.data_factory import LoginDataFactory
from utils.gestures import Gestures
from utils.wait_utils import WaitUtils


SCREENSHOT_DIR = os.getenv("SCREENSHOT_DIR", "reports/android_screenshots")
DEFAULT_TIMEOUT = int(os.getenv("APPIUM_DEFAULT_TIMEOUT", "20"))


@pytest.fixture(autouse=True)
def _capture_screenshot_on_failure(request, driver):
    """Attach a screenshot to the test artifact directory on any test failure."""
    yield
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call is not None and rep_call.failed:
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_name = request.node.name.replace("/", "_")
        path = os.path.join(SCREENSHOT_DIR, f"{safe_name}_{timestamp}.png")
        try:
            driver.get_screenshot_as_file(path)
        except Exception:
            pass


@pytest.fixture
def login_page(driver):
    """Return an initialized LoginPage POM bound to the active driver."""
    return LoginPage(driver)


@pytest.fixture
def home_page(driver):
    """Return an initialized HomePage POM bound to the active driver."""
    return HomePage(driver)


@pytest.fixture
def login_data():
    """Provide the standard test-data set for the login feature."""
    return LoginDataFactory()


@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.self_heal
def test_login_screen_api_integration_TC_SCRUM_42_001_negative_invalid_input_for_login_screen_api_integration(
    driver, login_page, login_data
):
    """
    test_id: TC_SCRUM-42_001
    jira_story: SCRUM-42
    expected_result: Appropriate validation error is shown; no data is corrupted.
    """
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature (Login Screen).
    login_page.open()
    wait.until(EC.visibility_of_element_located(
        (AppiumBy.ID, f"{os.getenv('ANDROID_APP_PACKAGE')}:id/usernameField")
    ))

    # Step 2: Submit invalid or empty data.
    invalid_creds = login_data.invalid_credentials()
    login_page.enter_username(invalid_creds["username"])
    login_page.enter_password(invalid_creds["password"])
    login_page.tap_submit()

    # Step 3: Observe the system response.
    error_element = wait.until(EC.visibility_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, "loginErrorMessage")
    ))

    error_text = error_element.text
    assert error_element.is_displayed(), "Validation error banner was not displayed."
    assert error_text.strip() != "", "Validation error message is empty."
    assert not login_page.is_home_screen_displayed(), (
        "User was unexpectedly navigated to the Home screen on invalid input."
    )
    assert login_page.is_on_login_screen(), (
        "Login screen no longer visible after invalid submission — possible state corruption."
    )


@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.self_heal
def test_login_screen_api_integration_TC_SCRUM_42_002_edge_case_boundary_values_for_login_screen_api_integration(
    driver, login_page, login_data
):
    """
    test_id: TC_SCRUM-42_002
    jira_story: SCRUM-42
    expected_result: System handles the boundary value gracefully without errors.
    """
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)
    gestures = Gestures(driver)

    # Step 1: Navigate to the feature (Login Screen).
    login_page.open()
    username_field = wait.until(EC.visibility_of_element_located(
        (AppiumBy.ID, f"{os.getenv('ANDROID_APP_PACKAGE')}:id/usernameField")
    ))

    # Step 2: Enter a boundary or extreme value.
    boundary_data = login_data.boundary_credentials()
    login_page.enter_username(boundary_data["username"])

    # Scroll to reveal the password field on smaller viewports using W3C Actions.
    gestures.scroll_to_element(
        locator=(AppiumBy.ID, f"{os.getenv('ANDROID_APP_PACKAGE')}:id/passwordField"),
        max_swipes=3,
    )
    login_page.enter_password(boundary_data["password"])

    # Step 3: Submit and verify behaviour.
    login_page.tap_submit()

    # The system must respond — either with a validation message or a normal flow —
    # without crashing or producing an uncaught error dialog.
    WaitUtils.wait_for_any(
        driver,
        locators=[
            (AppiumBy.ACCESSIBILITY_ID, "loginErrorMessage"),
            (AppiumBy.ACCESSIBILITY_ID, "homeScreenRoot"),
        ],
        timeout=DEFAULT_TIMEOUT,
    )

    assert not login_page.is_crash_dialog_displayed(), (
        "App crash dialog appeared on boundary input — unhandled edge case."
    )
    assert not login_page.is_anr_dialog_displayed(), (
        "ANR dialog appeared on boundary input — unhandled edge case."
    )
    assert login_page.is_response_state_stable(), (
        "Login screen entered an unstable state after boundary submission."
    )


@pytest.mark.smoke
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.self_heal
def test_login_screen_api_integration_TC_SCRUM_42_003_smoke_primary_flow_for_login_screen_api_integration(
    driver, login_page, home_page, login_data
):
    """
    test_id: TC_SCRUM-42_003
    jira_story: SCRUM-42
    expected_result: Core functionality works end-to-end.
    """
    wait = WebDriverWait(driver, DEFAULT_TIMEOUT)

    # Step 1: Navigate to the feature (Login Screen).
    login_page.open()
    wait.until(EC.visibility_of_element_located(
        (AppiumBy.ID, f"{os.getenv('ANDROID_APP_PACKAGE')}:id/usernameField")
    ))

    # Step 2: Complete the primary happy-path flow.
    valid_creds = login_data.valid_credentials()
    login_page.enter_username(valid_creds["username"])
    login_page.enter_password(valid_creds["password"])
    login_page.tap_submit()

    # Step 3: Confirm the success state.
    home_root = wait.until(EC.visibility_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, "homeScreenRoot")
    ))

    assert home_root.is_displayed(), "Home screen root was not visible after login."
    assert home_page.is_loaded(), "Home page reported as not fully loaded after login."
    assert home_page.get_logged_in_username() == valid_creds["username"], (
        "Logged-in user does not match the credentials submitted."
    )
    assert not login_page.is_on_login_screen(), (
        "Still on Login screen after a successful login submission."
    )