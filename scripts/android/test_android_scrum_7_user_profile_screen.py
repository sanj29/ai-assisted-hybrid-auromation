"""
Test module for Jira Story SCRUM-7: User Profile Screen.

This module contains automated UI tests for the User Profile Screen feature
on Android native app, covering negative validation, boundary edge cases,
and the primary smoke happy-path flow. Tests are executed via Appium 2.x
using the Page Object Model pattern.
"""
import os
import pytest
from appium.webdriver.common.appiumby import AppiumBy
from appium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from pages.web.login_page import LoginPage
from pages.web.home_page import HomePage
from pages.android.user_profile_page import UserProfilePage
from utils.gestures import tap, swipe, scroll_to_element
from utils.wait_utils import wait_for_element, wait_for_visibility
from utils.data_factory import (
    get_valid_profile_data,
    get_invalid_profile_data,
    get_boundary_profile_data,
)


DEFAULT_TIMEOUT = 20


@pytest.fixture(autouse=True)
def screenshot_on_failure(request, driver):
    """Capture a screenshot to ./screenshots/ when a test fails."""
    yield
    if request.node.rep_call.failed if hasattr(request.node, "rep_call") else False:
        screenshots_dir = os.path.join(os.getcwd(), "screenshots")
        os.makedirs(screenshots_dir, exist_ok=True)
        screenshot_path = os.path.join(
            screenshots_dir, f"{request.node.name}.png"
        )
        try:
            driver.get_screenshot_as_file(screenshot_path)
        except Exception:
            pass


@pytest.fixture
def authenticated_profile_screen(driver):
    """Precondition: ensure user is authenticated and lands on the profile screen."""
    login_page = LoginPage(driver)
    home_page = HomePage(driver)
    user_profile_page = UserProfilePage(driver)

    if not login_page.is_user_logged_in():
        login_page.login_with_valid_credentials()

    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        lambda d: home_page.is_loaded()
    )
    home_page.open_user_profile()

    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        lambda d: user_profile_page.is_loaded()
    )
    return user_profile_page


@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.validation
@pytest.mark.self_heal
def test_user_profile_screen_TC_SCRUM_7_001_negative_invalid_input_for_user_profile_screen(
    driver, authenticated_profile_screen
):
    """
    test_id: TC_SCRUM-7_001
    jira_story: SCRUM-7
    expected_result: Appropriate validation error is shown; no data is corrupted.
    """
    profile_page = authenticated_profile_screen
    invalid_data = get_invalid_profile_data()

    # Step 1: Navigate to the feature (already on profile screen via fixture)
    assert profile_page.is_loaded(), "User Profile Screen failed to load"

    # Step 2: Submit invalid or empty data
    profile_page.clear_all_fields()
    profile_page.enter_full_name(invalid_data["full_name"])
    profile_page.enter_email(invalid_data["email"])
    profile_page.enter_phone(invalid_data["phone"])
    profile_page.tap_save_button()

    # Step 3: Observe the system response
    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        lambda d: profile_page.is_validation_error_displayed()
    )

    error_message = profile_page.get_validation_error_message()
    assert error_message, "Expected validation error message to be displayed"
    assert profile_page.is_validation_error_displayed(), (
        "Validation error indicator was not shown for invalid input"
    )
    assert not profile_page.is_save_success_toast_displayed(), (
        "Profile should not have been saved with invalid data"
    )
    assert profile_page.get_persisted_full_name() != invalid_data["full_name"], (
        "Invalid data should not be persisted to the profile"
    )


@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.boundary
@pytest.mark.self_heal
def test_user_profile_screen_TC_SCRUM_7_002_edge_case_boundary_values_for_user_profile_screen(
    driver, authenticated_profile_screen
):
    """
    test_id: TC_SCRUM-7_002
    jira_story: SCRUM-7
    expected_result: System handles the boundary value gracefully without errors.
    """
    profile_page = authenticated_profile_screen
    boundary_data = get_boundary_profile_data()

    # Step 1: Navigate to the feature (already on profile screen via fixture)
    assert profile_page.is_loaded(), "User Profile Screen failed to load"

    # Step 2: Enter a boundary or extreme value
    profile_page.clear_all_fields()

    scroll_to_element(driver, profile_page.full_name_field_locator)
    profile_page.enter_full_name(boundary_data["full_name_max_length"])

    scroll_to_element(driver, profile_page.bio_field_locator)
    profile_page.enter_bio(boundary_data["bio_max_length"])

    scroll_to_element(driver, profile_page.phone_field_locator)
    profile_page.enter_phone(boundary_data["phone_max_length"])

    # Step 3: Submit and verify behaviour
    scroll_to_element(driver, profile_page.save_button_locator)
    profile_page.tap_save_button()

    try:
        WebDriverWait(driver, DEFAULT_TIMEOUT).until(
            EC.any_of(
                EC.visibility_of_element_located(profile_page.success_toast_locator),
                EC.visibility_of_element_located(profile_page.validation_error_locator),
            )
        )
    except TimeoutException:
        pytest.fail("App did not respond to boundary value submission within timeout")

    assert not profile_page.is_app_crashed(), (
        "App must not crash on boundary input"
    )
    assert profile_page.is_loaded(), (
        "Profile screen should remain stable after boundary submission"
    )

    persisted_name = profile_page.get_persisted_full_name()
    assert len(persisted_name) <= len(boundary_data["full_name_max_length"]), (
        "Persisted full name length should not exceed the boundary input length"
    )


@pytest.mark.smoke
@pytest.mark.positive
@pytest.mark.medium
@pytest.mark.happy_path
@pytest.mark.self_heal
def test_user_profile_screen_TC_SCRUM_7_003_smoke_primary_flow_for_user_profile_screen(
    driver, authenticated_profile_screen
):
    """
    test_id: TC_SCRUM-7_003
    jira_story: SCRUM-7
    expected_result: Core functionality works end-to-end.
    """
    profile_page = authenticated_profile_screen
    valid_data = get_valid_profile_data()

    # Step 1: Navigate to the feature (already on profile screen via fixture)
    assert profile_page.is_loaded(), "User Profile Screen failed to load"

    # Step 2: Complete the primary happy-path flow
    profile_page.tap_edit_profile_button()

    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        lambda d: profile_page.is_edit_mode_active()
    )

    profile_page.clear_all_fields()
    profile_page.enter_full_name(valid_data["full_name"])
    profile_page.enter_email(valid_data["email"])
    profile_page.enter_phone(valid_data["phone"])

    scroll_to_element(driver, profile_page.save_button_locator)
    profile_page.tap_save_button()

    # Step 3: Confirm the success state
    WebDriverWait(driver, DEFAULT_TIMEOUT).until(
        EC.visibility_of_element_located(profile_page.success_toast_locator)
    )

    assert profile_page.is_save_success_toast_displayed(), (
        "Success toast should be visible after a valid save"
    )
    assert profile_page.get_persisted_full_name() == valid_data["full_name"], (
        "Saved full name does not match the input value"
    )
    assert profile_page.get_persisted_email() == valid_data["email"], (
        "Saved email does not match the input value"
    )
    assert profile_page.get_persisted_phone() == valid_data["phone"], (
        "Saved phone does not match the input value"
    )
    assert not profile_page.is_edit_mode_active(), (
        "Profile screen should exit edit mode after a successful save"
    )