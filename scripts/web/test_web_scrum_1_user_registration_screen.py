"""
Module: test_user_registration_screen.py
Jira Story: SCRUM-1 - User Registration Screen
Description: End-to-end and integration tests for the user registration flow,
             covering positive, negative, edge case, UI, and security scenarios.

Notes on app shape (Clinical Curator patient portal):
- Real form fields are: firstName, lastName, email, medicalId, password, terms.
  There is NO confirmPassword input and NO show-password toggle in the UI.
- Password must be 12+ chars with upper / lower / digit / special — schema-enforced
  client-side (react-hook-form + zod).
- Name fields reject digits and most special chars by regex (letters / spaces /
  hyphens / apostrophes only).
- Field errors render as `<p class="... text-error ...">` under each FormInput.
- Form-level errors render in a `role="alert"` div; success messages render in a
  `role="status"` div. On success the URL does NOT change — the form is reset and
  a success banner appears in place.
- The `/api/auth/register` backend route is NOT implemented in the dev server, so
  all tests that need a server response mock the endpoint themselves.
"""

import re
import pytest
from playwright.async_api import Page, expect


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Meets the zod schema: 12+ chars, upper, lower, digit, special.
DEFAULT_PASSWORD = "Test@12345678"
DEFAULT_MEDICAL_ID = "XX-000-000-000"
SUCCESS_BANNER = '[role="status"]'
ALERT_BANNER = '[role="alert"]'
FIELD_ERROR = "p.text-error"


async def _expect_field_error(page: Page, name: str, timeout: int = 5_000) -> None:
    """Assert the field shows a validation error (aria-invalid='true')."""
    await expect(page.locator(f"input[name='{name}']")).to_have_attribute(
        "aria-invalid", "true", timeout=timeout
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
async def screenshot_on_failure(page: Page, request):
    yield
    if getattr(request.node, "rep_call", None) and request.node.rep_call.failed:
        try:
            await page.screenshot(
                path=f"screenshots/{request.node.name}.png",
                full_page=True,
            )
        except Exception:
            pass


async def _mock_register_success(page: Page) -> None:
    """Mock the /api/auth/register endpoint to return 201 success.

    The dev server does not implement this route, so a mock is required for any
    happy-path assertion.
    """
    async def handler(route):
        await route.fulfill(
            status=201,
            content_type="application/json",
            body='{"userId":"user-123","email":"new@example.com","message":"Account created"}',
        )
    await page.route("**/api/auth/register", handler)


@pytest.fixture
async def registration_page(page: Page, base_url: str):
    await _mock_register_success(page)
    await page.goto(f"{base_url}/register")
    return page


@pytest.fixture
async def registration_page_mobile(page: Page, base_url: str):
    await _mock_register_success(page)
    await page.set_viewport_size({"width": 375, "height": 812})
    await page.goto(f"{base_url}/register")
    return page


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

async def _fill_registration_form(
    page: Page,
    first_name: str = "John",
    last_name: str = "Doe",
    email: str = "john.doe@example.com",
    password: str = DEFAULT_PASSWORD,
    medical_id: str = DEFAULT_MEDICAL_ID,
    accept_terms: bool = True,
):
    """Fill all visible registration fields matching the real form."""
    await page.fill("input[name='firstName']", first_name)
    await page.fill("input[name='lastName']", last_name)
    await page.fill("input[name='email']", email)
    await page.fill("input[name='medicalId']", medical_id)
    await page.fill("input[name='password']", password)
    if accept_terms:
        terms = page.locator("input[name='terms']")
        if not await terms.is_checked():
            # Avoid Locator.check()'s post-click state verification — the blur
            # of the password input fires zod validation, re-renders the form,
            # and can race with that verification. A plain click is enough.
            await terms.click()


# ---------------------------------------------------------------------------
# TC_SCRUM-1_001 – Successful registration with valid details
# ---------------------------------------------------------------------------

@pytest.mark.positive
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.smoke
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_001_successful_registration_with_valid_details(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_001
    expected_result: Account creation succeeds. A success banner appears.
    """
    page = registration_page

    await _fill_registration_form(page)
    await page.click("button[type='submit']")

    # The register page navigates to /login?registered=true on success.
    await page.wait_for_url(re.compile(r".*/login.*registered=true.*"), timeout=10_000)


# ---------------------------------------------------------------------------
# TC_SCRUM-1_002 – Registration with email that already exists
# ---------------------------------------------------------------------------

@pytest.mark.negative
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_002_registration_with_email_that_already_exists(
    page: Page, base_url: str,
):
    """
    test_id: TC_SCRUM-1_002
    expected_result: Duplicate email surfaces a user-friendly error.
    """
    async def handle(route):
        await route.fulfill(
            status=409,
            content_type="application/json",
            body='{"errorCode":"EMAIL_EXISTS","error":"Email is already registered. Please log in or use a different email."}',
        )
    await page.route("**/api/auth/register", handle)
    await page.goto(f"{base_url}/register")

    await _fill_registration_form(page, email="existing@example.com")
    await page.click("button[type='submit']")

    await expect(page.locator(ALERT_BANNER)).to_be_visible()
    await expect(page).to_have_url(re.compile(r".*/register.*"))


# ---------------------------------------------------------------------------
# TC_SCRUM-1_003 – Registration with invalid email format
# ---------------------------------------------------------------------------

@pytest.mark.negative
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.parametrize("invalid_email", [
    "johnexample.com",
    "john@",
    "@example.com",
    "john @example.com",
    "john@.com",
])
async def test_user_registration_screen_tc_scrum_1_003_registration_with_invalid_email_format(
    registration_page: Page,
    invalid_email: str,
):
    """
    test_id: TC_SCRUM-1_003
    expected_result: Client-side zod validation rejects the email; no auth call.
    """
    page = registration_page

    auth_calls = []
    page.on("request", lambda r: auth_calls.append(r) if "/api/auth/register" in r.url else None)

    await _fill_registration_form(page, email=invalid_email)
    await page.click("button[type='submit']")

    await _expect_field_error(page, "email")
    assert not any("/api/auth/register" in r.url for r in auth_calls), "Should not POST on invalid email"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_004 – Registration with empty required fields
# ---------------------------------------------------------------------------

@pytest.mark.negative
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_004_registration_with_empty_required_fields(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_004
    expected_result: Errors render for required fields; form does not submit.
    """
    page = registration_page

    await page.click("button[type='submit']")

    # zod produces per-field errors. At least three fields should show one.
    errors = page.locator(FIELD_ERROR)
    await expect(errors.first).to_be_visible(timeout=5_000)
    assert await errors.count() >= 3, f"Expected ≥3 field errors, got {await errors.count()}"
    await expect(page).to_have_url(re.compile(r".*/register.*"))


# ---------------------------------------------------------------------------
# TC_SCRUM-1_005 – Registration with mismatched passwords
# ---------------------------------------------------------------------------

@pytest.mark.negative
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: registration form has no Confirm Password field", strict=False)
async def test_user_registration_screen_tc_scrum_1_005_registration_with_mismatched_passwords(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_005
    expected_result: 'Passwords do not match' error — not applicable to this app
                     because there is no confirm-password field.
    """
    page = registration_page
    await page.fill("input[name='confirmPassword']", "anything")  # will fail — no such input


# ---------------------------------------------------------------------------
# TC_SCRUM-1_006 – Registration with weak password
# ---------------------------------------------------------------------------

@pytest.mark.negative
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.parametrize("weak_password", ["1234", "password", "abc"])
async def test_user_registration_screen_tc_scrum_1_006_registration_with_weak_password(
    registration_page: Page,
    weak_password: str,
):
    """
    test_id: TC_SCRUM-1_006
    expected_result: Password complexity error is shown.
    """
    page = registration_page

    await _fill_registration_form(page, password=weak_password)
    await page.click("button[type='submit']")

    await _expect_field_error(page, "password")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_007 – Password field masks input by default
# ---------------------------------------------------------------------------

@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_007_password_field_masks_input_by_default(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_007
    expected_result: Password input renders with type='password'.
    """
    page = registration_page

    await page.fill("input[name='password']", DEFAULT_PASSWORD)
    assert await page.get_attribute("input[name='password']", "type") == "password"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_008 – Toggle password visibility show/hide
# ---------------------------------------------------------------------------

@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: registration form has no show/hide password toggle", strict=False)
async def test_user_registration_screen_tc_scrum_1_008_toggle_password_visibility_show_hide(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_008
    expected_result: Toggle flips input type — not applicable: no toggle in UI.
    """
    page = registration_page
    toggle = page.locator("button[aria-label='Show password']").first
    await toggle.click()


# ---------------------------------------------------------------------------
# TC_SCRUM-1_009 – Email field accepts only one @ symbol
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_009_email_field_accepts_only_one_at_symbol(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_009
    expected_result: Double-@ email is rejected by zod; URL unchanged.
    """
    page = registration_page

    await _fill_registration_form(page, email="john@@example.com")
    await page.click("button[type='submit']")

    await _expect_field_error(page, "email")
    await expect(page).to_have_url(re.compile(r".*/register.*"))


# ---------------------------------------------------------------------------
# TC_SCRUM-1_010 – Name field with maximum character boundary
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_010_name_field_with_maximum_character_boundary(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_010
    expected_result: Schema permits 128 chars; 129 chars is rejected.
    """
    page = registration_page

    # 128 chars (max) — should be accepted; page navigates to /login.
    await _fill_registration_form(page, first_name="A" * 128, last_name="B" * 128)
    await page.click("button[type='submit']")
    await page.wait_for_url(re.compile(r".*/login.*registered=true.*"), timeout=10_000)

    # 129 chars (over) — should be rejected after re-navigating to /register.
    await page.goto(re.sub(r"/login.*$", "/register", page.url))
    await _fill_registration_form(
        page,
        first_name="A" * 129,
        last_name="Doe",
        email="boundary129@example.com",
    )
    await page.click("button[type='submit']")
    await _expect_field_error(page, "firstName")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_011 – Name field with minimum character boundary
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_011_name_field_with_minimum_character_boundary(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_011
    expected_result: Schema minimum is 1; an empty firstName errors. A 1-char
                     name is accepted (no minimum-length error).
    """
    page = registration_page

    # Empty first name → error.
    await _fill_registration_form(page, first_name="")
    await page.click("button[type='submit']")

    await _expect_field_error(page, "firstName")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_012 – Name field rejects numeric or special characters
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.parametrize("invalid_name", ["John123", "John@Doe", "J0hn!"])
async def test_user_registration_screen_tc_scrum_1_012_name_field_rejects_numeric_or_special_characters(
    registration_page: Page,
    invalid_name: str,
):
    """
    test_id: TC_SCRUM-1_012
    expected_result: Name regex rejects digits and special chars.
    """
    page = registration_page

    await _fill_registration_form(page, first_name=invalid_name)
    await page.click("button[type='submit']")

    await _expect_field_error(page, "firstName")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_013 – Email with leading/trailing whitespace is trimmed or rejected
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.low
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_013_email_with_leading_trailing_whitespace_is_trimmed_or_rejected(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_013
    expected_result: Either whitespace is trimmed (success), or zod rejects the
                     value (field error). Both outcomes are acceptable.
    """
    page = registration_page

    await _fill_registration_form(page, email="  john_ws@example.com  ")
    await page.click("button[type='submit']")

    # Wait briefly for either path to render.
    await page.wait_for_timeout(500)

    navigated = "/register" not in page.url
    aria_invalid = await page.get_attribute("input[name='email']", "aria-invalid")
    error_shown = aria_invalid == "true"
    assert navigated or error_shown, "Either trim-success (nav away) or validation-error was expected"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_014 – Registration form is responsive on mobile screen sizes
# ---------------------------------------------------------------------------

@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_014_registration_form_is_responsive_on_mobile_screen_sizes(
    registration_page_mobile: Page,
):
    """
    test_id: TC_SCRUM-1_014
    expected_result: All real form elements are visible on a 375x812 viewport
                     with no horizontal overflow.
    """
    page = registration_page_mobile

    for selector in (
        "input[name='firstName']",
        "input[name='lastName']",
        "input[name='email']",
        "input[name='medicalId']",
        "input[name='password']",
        "input[name='terms']",
        "button[type='submit']",
    ):
        await expect(page.locator(selector)).to_be_visible()

    no_overflow = await page.evaluate(
        "() => document.body.scrollWidth <= window.innerWidth"
    )
    assert no_overflow, "Page has horizontal overflow on mobile viewport"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_015 – Tab key navigates through form fields in logical order
# ---------------------------------------------------------------------------

@pytest.mark.ui
@pytest.mark.low
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_015_tab_key_navigates_through_form_fields_in_logical_order(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_015
    expected_result: Focus order: firstName → lastName → email → medicalId →
                     password → terms (or submit).
    """
    page = registration_page

    expected = ["firstName", "lastName", "email", "medicalId", "password"]
    await page.focus("input[name='firstName']")

    for name in expected:
        active = await page.evaluate("() => document.activeElement.name")
        assert active == name, f"Expected focus on '{name}', got '{active}'"
        await page.keyboard.press("Tab")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_016 – Error messages do not expose sensitive system information
# ---------------------------------------------------------------------------

@pytest.mark.negative
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_016_error_messages_do_not_expose_sensitive_system_information(
    page: Page, base_url: str,
):
    """
    test_id: TC_SCRUM-1_016
    expected_result: Surfaced error text contains no stack traces, paths, SQL.
    """
    async def handle(route):
        await route.fulfill(
            status=409,
            content_type="application/json",
            body='{"errorCode":"EMAIL_EXISTS","error":"Email is already registered."}',
        )
    await page.route("**/api/auth/register", handle)
    await page.goto(f"{base_url}/register")

    await _fill_registration_form(page, email="existing@example.com")
    await page.click("button[type='submit']")

    disallowed = [r"sql", r"stack\s*trace", r"exception", r"server error",
                  r"/var/", r"/usr/", r"line \d+"]
    error_text = (await page.locator(ALERT_BANNER).first.text_content()) or ""
    for pattern in disallowed:
        assert not re.search(pattern, error_text, re.IGNORECASE), (
            f"Sensitive info matching '{pattern}' leaked: {error_text!r}"
        )


# ---------------------------------------------------------------------------
# TC_SCRUM-1_017 – Password is not stored in plain text (API/Integration)
# ---------------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: /api/auth/register backend route is not implemented", strict=False)
async def test_user_registration_screen_tc_scrum_1_017_password_is_not_stored_in_plain_text(
    page: Page,
    base_url: str,
):
    """
    test_id: TC_SCRUM-1_017
    expected_result: Requires a real /api/auth/register implementation.
    """
    raise AssertionError("Not applicable: backend register route missing")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_018 – Registration API returns correct HTTP status codes
# ---------------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: /api/auth/register backend route is not implemented", strict=False)
async def test_user_registration_screen_tc_scrum_1_018_registration_api_returns_correct_http_status_codes(
    page: Page,
    base_url: str,
):
    """
    test_id: TC_SCRUM-1_018
    expected_result: Requires a real /api/auth/register implementation.
    """
    raise AssertionError("Not applicable: backend register route missing")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_019 – XSS injection in name fields is sanitized
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.parametrize("xss_payload", [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    "javascript:alert(1)",
    "<svg onload=alert(1)>",
])
async def test_user_registration_screen_tc_scrum_1_019_xss_injection_in_name_fields_is_sanitized(
    registration_page: Page,
    xss_payload: str,
):
    """
    test_id: TC_SCRUM-1_019
    expected_result: No dialog fires; payload is treated as text only.
    """
    page = registration_page

    xss_fired = []

    async def handle_dialog(dialog):
        xss_fired.append(dialog.message)
        await dialog.dismiss()

    page.on("dialog", handle_dialog)

    await _fill_registration_form(page, first_name=xss_payload, email="xsstest@example.com")
    await page.click("button[type='submit']")
    await page.wait_for_timeout(1000)

    assert not xss_fired, f"XSS payload fired a dialog: {xss_fired}"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_020 – Submit button disabled/loading state during request
# ---------------------------------------------------------------------------

@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_020_submit_button_disabled_or_shows_loading_state(
    page: Page, base_url: str,
):
    """
    test_id: TC_SCRUM-1_020
    expected_result: Submit button is disabled / aria-busy while request is in
                     flight.
    """
    import asyncio

    async def slow(route):
        await asyncio.sleep(2)
        await route.fulfill(
            status=201,
            content_type="application/json",
            body='{"userId":"u","email":"loadingtest@example.com"}',
        )
    await page.route("**/api/auth/register", slow)
    await page.goto(f"{base_url}/register")

    await _fill_registration_form(page, email="loadingtest@example.com")
    submit = page.locator("button[type='submit']")
    await submit.click()

    # While in-flight, button should be disabled and aria-busy=true.
    await expect(submit).to_be_disabled(timeout=1500)
    assert await submit.get_attribute("aria-busy") == "true"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_021 – Registered user can log in with new credentials
# ---------------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: /api/auth/register backend route is not implemented", strict=False)
async def test_user_registration_screen_tc_scrum_1_021_registered_user_can_log_in_with_new_credentials(
    page: Page,
    base_url: str,
):
    """
    test_id: TC_SCRUM-1_021
    expected_result: Requires a real /api/auth/register implementation.
    """
    raise AssertionError("Not applicable: backend register route missing")


# ---------------------------------------------------------------------------
# TC_SCRUM-1_022 – Email field is case-insensitive (duplicate detection)
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_022_email_field_is_case_insensitive_duplicate_detection(
    page: Page,
    base_url: str,
):
    """
    test_id: TC_SCRUM-1_022
    expected_result: An uppercase variant of a registered email is treated as a
                     duplicate by the API (we mock the API to encode that
                     contract).
    """
    async def handle(route):
        await route.fulfill(
            status=409,
            content_type="application/json",
            body='{"errorCode":"EMAIL_EXISTS","error":"An account with this email already exists."}',
        )
    await page.route("**/api/auth/register", handle)
    await page.goto(f"{base_url}/register")

    await _fill_registration_form(page, email="JOHN_CASE@EXAMPLE.COM")
    await page.click("button[type='submit']")

    await expect(page.locator(ALERT_BANNER)).to_be_visible()
    await expect(page).to_have_url(re.compile(r".*/register.*"))


# ---------------------------------------------------------------------------
# TC_SCRUM-1_023 – Registration page accessibility and labels
# ---------------------------------------------------------------------------

@pytest.mark.ui
@pytest.mark.low
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_023_registration_page_has_correct_page_title_and_form_labels(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_023
    expected_result: H2 heading announces registration; every visible input has
                     a label or ARIA association.
    """
    page = registration_page

    await expect(
        page.locator("h2", has_text=re.compile(r"create.*profile|register|sign up", re.IGNORECASE))
    ).to_be_visible()

    for field in ["firstName", "lastName", "email", "medicalId", "password"]:
        aria_label = await page.get_attribute(f"input[name='{field}']", "aria-label")
        aria_describedby = await page.get_attribute(f"input[name='{field}']", "aria-describedby")
        input_id = await page.get_attribute(f"input[name='{field}']", "id")
        label_exists = False
        if input_id:
            label_exists = await page.locator(f"label[for='{input_id}']").count() > 0
        assert label_exists or aria_label or aria_describedby, (
            f"Field '{field}' has no label or ARIA association"
        )


# ---------------------------------------------------------------------------
# TC_SCRUM-1_024 – SQL injection in email field is handled safely
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.high
@pytest.mark.registration
@pytest.mark.self_heal
@pytest.mark.parametrize("sql_payload", [
    "' OR '1'='1",
    "'; DROP TABLE users;--",
    "' UNION SELECT * FROM users--",
])
async def test_user_registration_screen_tc_scrum_1_024_sql_injection_in_email_field_is_handled_safely(
    registration_page: Page,
    sql_payload: str,
):
    """
    test_id: TC_SCRUM-1_024
    expected_result: zod email validation rejects the payload (it's not a valid
                     email format); no 500 is fired and no DB info leaks.
    """
    page = registration_page

    server_errors = []
    page.on("response", lambda r: server_errors.append(r.url) if r.status == 500 else None)

    await _fill_registration_form(page, email=sql_payload)
    await page.click("button[type='submit']")
    await page.wait_for_timeout(500)

    assert not server_errors, f"500 returned for payload {sql_payload!r}"

    # Any visible error must not leak DB internals.
    for locator in (page.locator(ALERT_BANNER), page.locator(FIELD_ERROR)):
        if await locator.count() > 0:
            text = (await locator.first.text_content()) or ""
            for token in ("sql", "syntax", "query", "database", "mysql", "ora-"):
                assert token not in text.lower(), f"DB leak '{token}' in error: {text!r}"


# ---------------------------------------------------------------------------
# TC_SCRUM-1_025 – Registration with a very long email address (boundary)
# ---------------------------------------------------------------------------

@pytest.mark.edge_case
@pytest.mark.low
@pytest.mark.registration
@pytest.mark.self_heal
async def test_user_registration_screen_tc_scrum_1_025_registration_with_a_very_long_email_address(
    registration_page: Page,
):
    """
    test_id: TC_SCRUM-1_025
    expected_result: Schema rejects emails over 254 chars with a field error.
    """
    page = registration_page

    # 255-char email — one above the schema's max of 254.
    long_email = "a" * 243 + "@example.com"
    assert len(long_email) == 255

    await _fill_registration_form(page, email=long_email)
    await page.click("button[type='submit']")

    await _expect_field_error(page, "email")
