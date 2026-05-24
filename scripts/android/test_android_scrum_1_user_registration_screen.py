"""
Android native tests for SCRUM-1: User Registration Screen
App: ai-sdlc-patient-portal (com.anonymous.mobile)
Screen: register.tsx  →  android/app/src/main/java/com/anonymous/mobile/MainActivity.kt

Locator strategy (React Native on Android):
  TextInput accessibilityLabel → content-desc → AppiumBy.ACCESSIBILITY_ID
  DatePickerDialog drums       → android.widget.NumberPicker
  Error text                   → XPath / UiAutomator text fallback
  Submit                       → ACCESSIBILITY_ID "Create Account"

Run:
    # List tests
    pytest scripts/test_android_scrum_1_user_registration_screen.py --co -q

    # Smoke only
    pytest scripts/test_android_scrum_1_user_registration_screen.py -m smoke -v

    # All tests
    pytest scripts/test_android_scrum_1_user_registration_screen.py -v
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from pages.android.register_screen import RegisterScreen

# ── helpers ──────────────────────────────────────────────────────────────────

def dismiss_dev_overlays(driver):
    """Dismiss Metro / LogBox dev overlays.

    The RN LogBox notification ("!, Open debugger to view warnings.") sits at
    the bottom of the screen and intercepts taps on the form's submit button.
    We tap it to open the LogBox modal, then tap Dismiss to clear it.
    """
    import time
    from appium.webdriver.common.appiumby import AppiumBy

    # Standard "Dismiss" button (red error overlays)
    for _ in range(3):
        btns = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, "Dismiss")
        if not btns:
            break
        btns[0].click()
        time.sleep(1)

    # LogBox warning notification at the bottom — tap the close (X) button
    # at the right edge of the banner. Tapping the banner body would instead
    # open the RN dev tools overlay, so we compute the X button position
    # from the banner's bounds.
    for _ in range(3):
        warns = driver.find_elements(
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().descriptionStartsWith("!,")',
        )
        if not warns:
            break
        rect = warns[0].rect  # {'x','y','width','height'}
        # The X close button sits on the right side of the banner. Use a tap
        # ~5% of width inset from the right edge, vertically centered.
        cx = rect["x"] + rect["width"] - max(40, rect["width"] // 20)
        cy = rect["y"] + rect["height"] // 2
        driver.execute_script("mobile: clickGesture", {"x": cx, "y": cy})
        time.sleep(1)


def navigate_to_register(driver):
    """
    App launches on the index screen (Patient Portal splash) with
    'Create Account' and 'Sign In' buttons.
    Tap 'Create Account' to reach the registration screen.
    """
    from appium.webdriver.common.appiumby import AppiumBy
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    import time

    # Dismiss any dev overlays first
    time.sleep(3)
    dismiss_dev_overlays(driver)

    wait = WebDriverWait(driver, 15)
    # Index screen has "Create Account" (goes to register) and "Sign In" (goes to login)
    for label in ("Create Account", "Register", "Sign Up"):
        els = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, label)
        if els:
            els[0].click()
            time.sleep(2)
            # Re-dismiss: warnings often re-appear after a screen mount
            dismiss_dev_overlays(driver)
            return
    # Fallback: text match
    wait.until(EC.presence_of_element_located((
        AppiumBy.ANDROID_UIAUTOMATOR,
        'new UiSelector().text("Create Account")',
    ))).click()
    dismiss_dev_overlays(driver)


@pytest.fixture
def register_screen(driver):
    navigate_to_register(driver)
    return RegisterScreen(driver)


# ── TC_SCRUM-1_001: Happy path — successful registration ─────────────────────

@pytest.mark.android
@pytest.mark.smoke
@pytest.mark.positive
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_001_successful_registration(
    driver, register_screen
):
    """
    TC_SCRUM-1_001
    Jira: SCRUM-1
    Expected: Account created; app navigates to login screen.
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

    # After success router.replace("/login") is called — login screen loads
    WebDriverWait(driver, 20).until(
        EC.presence_of_element_located((AppiumBy.ACCESSIBILITY_ID, "Email"))
    )
    # "Create Account" button should no longer be present
    btns = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, "Create Account")
    assert len(btns) == 0, "Still on registration screen after successful registration"


# ── TC_SCRUM-1_004: Empty required fields ────────────────────────────────────

@pytest.mark.android
@pytest.mark.negative
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_004_empty_required_fields(register_screen):
    """
    TC_SCRUM-1_004
    Jira: SCRUM-1
    Expected: Error 'Please fill in all required fields.' shown; no navigation.
    """
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert "fill in all required fields" in error.lower(), (
        f"Expected required-fields error, got: '{error}'"
    )


# ── TC_SCRUM-1_005: Mismatched passwords ─────────────────────────────────────

@pytest.mark.android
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
    register_screen.set_dob_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert "passwords do not match" in error.lower(), (
        f"Expected mismatch error, got: '{error}'"
    )


# ── TC_SCRUM-1_006: Weak password variants (parametrized) ────────────────────

@pytest.mark.android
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
    register_screen.set_dob_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert expected_fragment.lower() in error.lower(), (
        f"Expected '{expected_fragment}' in error for password '{weak_pwd}', got: '{error}'"
    )


# ── TC_SCRUM-1_007: Password masked by default ───────────────────────────────

@pytest.mark.android
@pytest.mark.ui
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_007_password_masked_by_default(
    register_screen,
):
    """
    TC_SCRUM-1_007
    Jira: SCRUM-1
    Expected: Password field is masked (password attribute = true) by default.
    """
    from appium.webdriver.common.appiumby import AppiumBy

    register_screen.fill_password("Test@1234")
    field = register_screen.driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Password")
    # On Android, 'password' attribute is 'true' when secureTextEntry is active
    assert field.get_attribute("password") == "true", (
        "Password field should be masked by default"
    )


# ── TC_SCRUM-1_008: Show/hide password toggle ────────────────────────────────

@pytest.mark.android
@pytest.mark.ui
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_008_password_show_hide_toggle(
    register_screen,
):
    """
    TC_SCRUM-1_008
    Jira: SCRUM-1
    Expected: Toggle reveals then re-masks password characters.
    """
    from appium.webdriver.common.appiumby import AppiumBy

    register_screen.fill_password("Test@1234")

    field = register_screen.driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Password")
    assert field.get_attribute("password") == "true", \
        "Password should be masked before toggle"

    register_screen.tap_show_password()
    field = register_screen.driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Password")
    assert field.get_attribute("password") != "true", \
        "Password should be visible after Show tap"

    register_screen.tap_hide_password()
    field = register_screen.driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Password")
    assert field.get_attribute("password") == "true", \
        "Password should be masked again after Hide tap"


# ── TC_SCRUM-1_010: 50-character name boundary ───────────────────────────────

@pytest.mark.android
@pytest.mark.edge_case
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_010_name_max_length_boundary(
    register_screen,
):
    """
    TC_SCRUM-1_010
    Jira: SCRUM-1
    Expected: 50-character first name accepted without name-validation error.
    """
    import time

    register_screen.fill_first_name("A" * 50)
    register_screen.fill_last_name("B" * 50)
    register_screen.fill_email(f"boundary+{int(time.time())}@example.com")
    register_screen.fill_password("Test@1234")
    register_screen.fill_confirm_password("Test@1234")
    register_screen.tap_dob_picker()
    register_screen.set_dob_spinner(1990, 6, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    assert "name" not in error.lower(), (
        f"Unexpected name error with 50-char name: '{error}'"
    )


# ── TC_SCRUM-1_016: Error message hides system internals ─────────────────────

@pytest.mark.android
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
    register_screen.set_dob_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    error = register_screen.error_text()
    forbidden = ["sql", "stack", "exception", "traceback", "internal server",
                 "500", "syntax error", "/usr/", "/var/", "dalvik"]
    for term in forbidden:
        assert term not in error.lower(), (
            f"Error exposes sensitive info ('{term}'): '{error}'"
        )


# ── TC_SCRUM-1_019: XSS payload in name field ────────────────────────────────

@pytest.mark.android
@pytest.mark.edge_case
@pytest.mark.high
def test_user_registration_screen_tc_scrum_1_019_xss_in_name_field(driver, register_screen):
    """
    TC_SCRUM-1_019
    Jira: SCRUM-1
    Expected: Script tag stored as plain text; no unexpected alert dialog.
    """
    from appium.webdriver.common.appiumby import AppiumBy

    register_screen.fill_first_name("<script>alert(1)</script>")
    register_screen.fill_email("xss@example.com")
    register_screen.fill_password("Test@1234")
    register_screen.fill_confirm_password("Test@1234")
    register_screen.tap_dob_picker()
    register_screen.set_dob_spinner(1990, 1, 15)
    register_screen.tap_create_account()

    # Native Android apps can't execute JS from input, but verify no crash dialog
    alerts = driver.find_elements(
        AppiumBy.ANDROID_UIAUTOMATOR,
        'new UiSelector().className("android.app.AlertDialog")',
    )
    assert len(alerts) == 0, "Unexpected AlertDialog appeared — possible XSS issue"


# ── TC_SCRUM-1_020: Loading spinner while request is in-flight ───────────────

@pytest.mark.android
@pytest.mark.ui
@pytest.mark.medium
def test_user_registration_screen_tc_scrum_1_020_submit_shows_loading_state(
    driver, register_screen
):
    """
    TC_SCRUM-1_020
    Jira: SCRUM-1
    Expected: ProgressBar (ActivityIndicator) shown immediately after tapping
              Create Account with valid data.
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
            EC.presence_of_element_located((
                AppiumBy.ANDROID_UIAUTOMATOR,
                'new UiSelector().className("android.widget.ProgressBar")',
            ))
        )
        loading_shown = True
    except Exception:
        loading_shown = False

    assert loading_shown, "ProgressBar not shown after tapping Create Account"


# ── TC_SCRUM-1_021: E2E — register then login ────────────────────────────────

@pytest.mark.android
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

    # ── Step 1: Register ──
    # NOTE: backend regex on FullName is ^[A-Za-zÀ-ſ'\- ]+$ (letters,
    # extended Latin, apostrophe, hyphen, space). Digits are rejected, so
    # "E2E User" → "fullName may include letters..." error. Use a digit-free
    # placeholder that still conveys this is the E2E test fixture.
    register_screen.fill_valid_registration(
        first_name="EndToEnd",
        last_name="User",
        email=unique_email,
        password=password,
        confirm_password=password,
    )
    register_screen.tap_create_account()

    # Wait for login screen, then let it settle: the screen briefly mounts
    # before its inputs are stable, causing StaleElementReferenceException
    # on send_keys if we type immediately.
    wait.until(EC.presence_of_element_located((AppiumBy.ACCESSIBILITY_ID, "Email")))
    time.sleep(1.5)

    # ── Step 2: Login with the same credentials ──
    driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Email").send_keys(unique_email)

    pwd_fields = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, "Password")
    assert pwd_fields, "Password field not found on login screen"
    pwd_fields[0].send_keys(password)

    # LogBox can re-render after the login screen mounts and intercept the
    # Sign In tap, just like it did on register. Dismiss it again here.
    dismiss_dev_overlays(driver)

    for label in ("Login", "Sign In", "Log In"):
        btns = driver.find_elements(AppiumBy.ACCESSIBILITY_ID, label)
        if btns:
            btns[0].click()
            break

    try:
        wait.until(EC.presence_of_element_located((
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().textContains("Home").clickable(false)'
            '.instance(0)',
        )))
        logged_in = True
    except Exception:
        # Fallback: look for any known home-screen accessibility label
        home_els = driver.find_elements(
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().descriptionContains("Home")',
        )
        logged_in = len(home_els) > 0

    assert logged_in, "Failed to reach home screen after register + login"
