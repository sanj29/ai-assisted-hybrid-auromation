"""
iOS native tests for SCRUM-1: User Registration Screen
App: ai-sdlc-patient-portal (com.anonymous.mobile)
Screen: register.tsx

Locators are driven by accessibilityLabel props set directly in the source:
  TextInput → accessibilityLabel={label}  (e.g. "First Name", "Email", …)
  DatePickerField Pressable → accessibilityLabel="Date of birth"
  Password toggle → accessibilityLabel="Show password" / "Hide password"
  Submit → accessibilityRole="button" + text "Create Account"

Run:
    pytest scripts/test_ios_scrum_1_user_registration_screen.py \
           --co -q                        # list tests
    pytest scripts/test_ios_scrum_1_user_registration_screen.py \
           -m smoke                       # smoke only
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pages.ios.register_screen import RegisterScreen
from pages.ios.login_screen import LoginScreen

# ── helpers ──────────────────────────────────────────────────────────────────

def dismiss_dev_overlays(driver):
    """Dismiss Metro / LogBox dev overlays.

    On iOS the RN LogBox notification ("Open debugger to view warnings.") sits
    above the form's submit button and intercepts taps the same way it does
    on Android. We tap the close button at the right edge of the banner.
    """
    import time
    from appium.webdriver.common.appiumby import AppiumBy

    # Standard "Dismiss" button on red error overlays
    for _ in range(3):
        btns = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, "Dismiss")
        if not btns:
            break
        btns[0].click()
        time.sleep(1)

    # LogBox warning notification — look for a clickable element whose label
    # starts with the LogBox prefix, then tap its right-edge close target.
    for _ in range(3):
        warns = driver.find_elements(
            AppiumBy.IOS_PREDICATE,
            'label BEGINSWITH "!" OR label CONTAINS "Open debugger to view"',
        )
        if not warns:
            break
        rect = warns[0].rect
        cx = rect["x"] + rect["width"] - max(40, rect["width"] // 20)
        cy = rect["y"] + rect["height"] // 2
        try:
            driver.execute_script("mobile: tap", {"x": cx, "y": cy})
        except Exception:
            break
        time.sleep(1)


def navigate_to_register(driver):
    """
    App opens on the index/splash screen with 'Create Account' and 'Sign In'.
    Tap 'Create Account' to reach the registration screen.
    """
    from appium.webdriver.common.appiumby import AppiumBy
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    import time

    time.sleep(4)
    dismiss_dev_overlays(driver)
    wait = WebDriverWait(driver, 20)
    # Index screen: "Create Account" navigates to register.tsx
    for label in ("Create Account", "Register", "Sign Up"):
        els = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, label)
        if els:
            els[0].click()
            time.sleep(2)
            # Re-dismiss: warnings often re-render after a screen mount
            dismiss_dev_overlays(driver)
            return
    wait.until(EC.presence_of_element_located(
        (AppiumBy.XPATH, '//*[contains(@label,"Create Account") or contains(@label,"Register")]')
    )).click()
    dismiss_dev_overlays(driver)


@pytest.fixture
def register_screen(driver):
    navigate_to_register(driver)
    return RegisterScreen(driver)


# ── TC_SCRUM-1_001: Happy path — successful registration ─────────────────────

@pytest.mark.ios
@pytest.mark.smoke
@pytest.mark.positive
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_001_successful_registration(driver, register_screen):
    """
    TC_SCRUM-1_001
    Jira: SCRUM-1
    Expected: Account created, user redirected to login screen.
    """
    import time
    from appium.webdriver.common.appiumby import AppiumBy
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    unique_email = f"john.doe+{int(time.time())}@example.com"

    register_screen.fill_valid_registration(
        first_name="John",
        last_name="Doe",
        email=unique_email,
        password="Test@1234",
        confirm_password="Test@1234",
        dob_year=1990,
        dob_month=1,
        dob_day=15,
    )
    register_screen.tap_create_account()

    # After success the app navigates to /login (router.replace("/login"))
    WebDriverWait(driver, 20).until(
        EC.presence_of_element_located((AppiumBy.ACCESSIBILITY_ID, "Email"))
    )
    # Verify we're on login: "Create Account" button no longer present
    btns = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, "Create Account")
    assert len(btns) == 0, "Still on registration screen after successful register"


# ── TC_SCRUM-1_004: Empty required fields ────────────────────────────────────

@pytest.mark.ios
@pytest.mark.negative
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_004_empty_required_fields(register_screen):
    """
    TC_SCRUM-1_004
    Jira: SCRUM-1
    Expected: Error 'Please fill in all required fields.' shown, no navigation.
    """
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert "fill in all required fields" in error.lower(), (
        f"Expected required-fields error, got: '{error}'"
    )


# ── TC_SCRUM-1_005: Mismatched passwords ────────────────────────────────────

@pytest.mark.ios
@pytest.mark.negative
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_005_mismatched_passwords(register_screen):
    """
    TC_SCRUM-1_005
    Jira: SCRUM-1
    Expected: Error 'Passwords do not match.' shown.
    """
    register_screen.fill_first_name("John")
    register_screen.fill_email("john@example.com")
    register_screen.fill_password("Test@1234")
    register_screen.fill_confirm_password("Test@5678")
    register_screen.tap_dob_picker()
    register_screen.set_dob_via_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert "passwords do not match" in error.lower(), (
        f"Expected passwords-mismatch error, got: '{error}'"
    )


# ── TC_SCRUM-1_006: Weak password variants ───────────────────────────────────

@pytest.mark.ios
@pytest.mark.negative
@pytest.mark.high
@pytest.mark.parametrize("weak_pwd,expected_fragment", [
    ("1234",        "at least 8 characters"),
    ("alllower1!",  "uppercase"),
    ("NoDigit!A",   "one number"),
    ("NoSpecial1A", "special character"),
])
def test_user_registration_screen_tc_scrum_1_006_weak_password(
    register_screen, weak_pwd, expected_fragment
):
    """
    TC_SCRUM-1_006
    Jira: SCRUM-1
    Expected: Password-policy error containing the relevant hint.
    """
    register_screen.fill_first_name("John")
    register_screen.fill_email("john@example.com")
    register_screen.fill_password(weak_pwd)
    register_screen.fill_confirm_password(weak_pwd)
    register_screen.tap_dob_picker()
    register_screen.set_dob_via_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert expected_fragment.lower() in error.lower(), (
        f"Expected '{expected_fragment}' in error for password '{weak_pwd}', got: '{error}'"
    )


# ── TC_SCRUM-1_007: Password masked by default ───────────────────────────────

@pytest.mark.ios
@pytest.mark.ui
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_007_password_masked_by_default(register_screen):
    """
    TC_SCRUM-1_007
    Jira: SCRUM-1
    Expected: Password field is masked (secureTextEntry=true) by default.
    """
    register_screen.fill_password("Test@1234")
    # iOS exposes masking via element type, not a `secureTextEntry` attribute:
    # XCUIElementTypeSecureTextField = masked.
    assert register_screen.is_password_masked(), \
        "Expected password to be masked by default"


# ── TC_SCRUM-1_008: Show/hide password toggle ────────────────────────────────

@pytest.mark.ios
@pytest.mark.ui
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_008_password_show_hide_toggle(register_screen):
    """
    TC_SCRUM-1_008
    Jira: SCRUM-1
    Expected: Toggle reveals then re-masks password characters.
    """
    register_screen.fill_password("Test@1234")
    # iOS reflects the secureTextEntry state via element class, not attribute:
    # XCUIElementTypeSecureTextField = masked, XCUIElementTypeTextField = visible.
    assert register_screen.is_password_masked(), "Password should be masked before toggle"
    register_screen.tap_show_password()
    assert not register_screen.is_password_masked(), "Password should be visible after Show tap"
    register_screen.tap_hide_password()
    assert register_screen.is_password_masked(), "Password should be masked again after Hide tap"


# ── TC_SCRUM-1_010: 50-character name boundary ───────────────────────────────

@pytest.mark.ios
@pytest.mark.edge_case
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_010_name_max_length_boundary(register_screen):
    """
    TC_SCRUM-1_010
    Jira: SCRUM-1
    Expected: 50-char first name accepted; no name-validation error.
    """
    import time

    register_screen.fill_first_name("A" * 50)
    register_screen.fill_last_name("B" * 50)
    register_screen.fill_email(f"boundary+{int(time.time())}@example.com")
    register_screen.fill_password("Test@1234")
    register_screen.fill_confirm_password("Test@1234")
    register_screen.tap_dob_picker()
    register_screen.set_dob_via_spinner(1990, 6, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert "name" not in error.lower(), (
        f"Unexpected name error with 50-char name: '{error}'"
    )


# ── TC_SCRUM-1_016: Error message hides system internals ─────────────────────

@pytest.mark.ios
@pytest.mark.negative
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_016_error_no_sensitive_info(register_screen):
    """
    TC_SCRUM-1_016
    Jira: SCRUM-1
    Expected: Error is user-friendly; no stack trace, SQL, or server details.
    """
    register_screen.fill_first_name("John")
    register_screen.fill_email("john@example.com")
    register_screen.fill_password("Test@1234")
    register_screen.fill_confirm_password("Test@1234")
    register_screen.tap_dob_picker()
    register_screen.set_dob_via_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    forbidden = ["sql", "stack", "exception", "traceback", "internal server",
                 "500", "syntax error", "/usr/", "/var/"]
    for term in forbidden:
        assert term not in error.lower(), (
            f"Error exposes sensitive info ('{term}'): '{error}'"
        )


# ── TC_SCRUM-1_019: XSS payload in name field ────────────────────────────────

@pytest.mark.ios
@pytest.mark.edge_case
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_019_xss_in_name_field(driver, register_screen):
    """
    TC_SCRUM-1_019
    Jira: SCRUM-1
    Expected: Script tag treated as plain text; no unexpected alert dialog.
    """
    from appium.webdriver.common.appiumby import AppiumBy

    register_screen.fill_first_name("<script>alert(1)</script>")
    register_screen.fill_email("xss@example.com")
    register_screen.fill_password("Test@1234")
    register_screen.fill_confirm_password("Test@1234")
    register_screen.tap_dob_picker()
    register_screen.set_dob_via_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    alerts = driver.find_elements(AppiumBy.XPATH, '//XCUIElementTypeAlert')
    assert len(alerts) == 0, "Unexpected alert dialog — possible XSS issue"


# ── TC_SCRUM-1_020: Loading spinner while request is in-flight ───────────────

@pytest.mark.ios
@pytest.mark.ui
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_020_submit_shows_loading_state(
    driver, register_screen
):
    """
    TC_SCRUM-1_020
    Jira: SCRUM-1
    Expected: ActivityIndicator appears immediately after tapping Create Account.
    """
    import time
    from appium.webdriver.common.appiumby import AppiumBy
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    register_screen.fill_valid_registration(
        email=f"loading+{int(time.time())}@example.com",
    )
    register_screen.tap_create_account()

    try:
        WebDriverWait(driver, 2).until(
            EC.presence_of_element_located(
                (AppiumBy.XPATH, '//XCUIElementTypeActivityIndicator')
            )
        )
        loading_shown = True
    except Exception:
        loading_shown = False

    assert loading_shown, "ActivityIndicator not shown after tapping Create Account"


# ── TC_SCRUM-1_021: E2E — register then login ────────────────────────────────

@pytest.mark.ios
@pytest.mark.integration
@pytest.mark.smoke
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_021_register_then_login(driver, register_screen):
    """
    TC_SCRUM-1_021
    Jira: SCRUM-1
    Expected: User registers successfully and can immediately log in.
    """
    import time
    from appium.webdriver.common.appiumby import AppiumBy
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    unique_email = f"e2e+{int(time.time())}@example.com"
    password = "Test@1234"
    wait = WebDriverWait(driver, 20)

    # ── Register ──
    # NOTE: backend regex on FullName is ^[A-Za-zÀ-ſ'\- ]+$ — digits are
    # rejected, so "E2E User" → "fullName may include letters..." error.
    # Use a digit-free placeholder that still conveys this is the E2E test.
    register_screen.fill_valid_registration(
        first_name="EndToEnd",
        last_name="User",
        email=unique_email,
        password=password,
        confirm_password=password,
    )
    register_screen.tap_create_account()

    # ── Login with same credentials ──
    login_screen = LoginScreen(driver)
    login_screen.wait_for_screen()
    login_screen.fill_email(unique_email)
    login_screen.fill_password(password)
    login_screen.dismiss_keyboard()
    # LogBox can re-render after the login screen mounts and intercept the
    # Sign In tap, just like on register. Dismiss it again here.
    dismiss_dev_overlays(driver)
    login_screen.tap_sign_in()

    try:
        wait.until(EC.presence_of_element_located(
            (AppiumBy.XPATH,
             '//*[contains(@label,"Home") or contains(@label,"Dashboard") '
             'or contains(@label,"Appointments")]')
        ))
        logged_in = True
    except Exception:
        logged_in = False

    assert logged_in, "Failed to reach home screen after register + login"
