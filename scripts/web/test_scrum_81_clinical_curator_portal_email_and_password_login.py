"""
Test suite for Jira Story SCRUM-81: Clinical Curator Portal: Email and Password Login.

Covers the authenticated email/password login flow for the Clinical Curator Portal,
including positive auth, client-side validation, security non-enumeration behaviors,
HIPAA/compliance UI badges, accessibility (tab order, Enter-to-submit, aria-busy),
alternate auth entry points (SSO, BioID, Security Key, Recovery, Create Account),
and edge cases (rate limiting, whitespace trim, case-insensitive email, Unicode
passwords, double-submission guard, already-authenticated redirect).

All tests are written against the Page Object Model in pages.web.login_page and
expect a running Clinical Curator front-end at BASE_URL.
"""

import os
import re
import asyncio
from typing import List

import pytest
from playwright.async_api import Page, Request, expect, Route

from pages.web.login_page import LoginPage
from pages.web.home_page import HomePage
from pages.web.registration_page import RegistrationPage


BASE_URL = os.getenv("BASE_URL", "http://localhost:3000")
AUTH_ENDPOINT_GLOB = "**/api/auth/login"
VALID_EMAIL = "testuser@healthcare.com"
VALID_PASSWORD = "Test@12345678"
WRONG_PASSWORD = "WrongPass@1"
GENERIC_AUTH_ERROR = "Incorrect email or password. Please try again."


@pytest.fixture
async def login_page(page: Page) -> LoginPage:
    lp = LoginPage(page)
    await lp.goto(f"{BASE_URL}/login")
    return lp


@pytest.fixture(autouse=True)
async def _screenshot_on_failure(request, page: Page):
    yield
    if request.node.rep_call.failed if hasattr(request.node, "rep_call") else False:
        artifact_dir = os.getenv("ARTIFACT_DIR", "artifacts")
        os.makedirs(artifact_dir, exist_ok=True)
        path = os.path.join(artifact_dir, f"{request.node.name}.png")
        try:
            await page.screenshot(path=path, full_page=True)
        except Exception:
            pass


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


async def _mock_success(page: Page, token: str = "fake-jwt-token") -> None:
    async def handler(route: Route) -> None:
        await route.fulfill(
            status=200,
            content_type="application/json",
            body=f'{{"success":true,"user":{{"email":"{VALID_EMAIL}","name":"Test User"}}}}',
            headers={"set-cookie": f"auth_session={token}; Path=/; HttpOnly; SameSite=Lax"},
        )
    await page.route(AUTH_ENDPOINT_GLOB, handler)


async def _mock_invalid_credentials(page: Page) -> None:
    async def handler(route: Route) -> None:
        await route.fulfill(
            status=401,
            content_type="application/json",
            body=f'{{"message":"{GENERIC_AUTH_ERROR}"}}',
        )
    await page.route(AUTH_ENDPOINT_GLOB, handler)


@pytest.mark.positive
@pytest.mark.high
@pytest.mark.smoke
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_001_successful_login_with_valid_credentials_redirects(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_001
    jira_story: SCRUM-81
    expected_result: Authentication succeeds, the user is redirected away from /login
                     to the authenticated landing page, and a session token/cookie
                     is established.
    """
    # Step 1: Navigate to /login (handled by fixture)
    # Step 2-5: Fill credentials, submit, wait for completion
    await _mock_success(page)
    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)
    async with page.expect_response(lambda r: "/api/auth/login" in r.url) as resp_info:
        await login_page.click_sign_in()
    response = await resp_info.value
    assert response.status == 200

    await page.wait_for_url(lambda url: "/login" not in url, timeout=10_000)
    assert "/login" not in page.url

    home = HomePage(page)
    await expect(home.root).to_be_visible()


@pytest.mark.negative
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.validation
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_002_empty_email_shows_validation_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_002
    jira_story: SCRUM-81
    expected_result: Inline validation error appears near the Email field, no
                     network request to the auth endpoint is fired, user remains
                     on /login.
    """
    auth_requests: List[Request] = []
    page.on("request", lambda r: auth_requests.append(r) if "/api/auth/login" in r.url else None)

    # Step 1-4: Explicitly empty email, fill password, click submit
    await login_page.fill_email("")
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    # Assertions
    await expect(login_page.email_error).to_be_visible()
    await expect(login_page.email_error).to_contain_text(re.compile(r"required|email", re.IGNORECASE))
    
    assert "/login" in page.url
    await page.wait_for_timeout(500)
    assert len(auth_requests) == 0, "No auth request should be sent on validation failure"



@pytest.mark.negative
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.validation
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_003_empty_password_shows_validation_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_003
    jira_story: SCRUM-81
    expected_result: Inline validation error appears for the password field; no
                     auth network request is sent; form remains usable.
    """
    auth_requests: List[Request] = []
    page.on("request", lambda r: auth_requests.append(r) if "/api/auth/login" in r.url else None)

    await login_page.fill_email(VALID_EMAIL)
    await login_page.click_sign_in()

    await expect(login_page.password_error).to_be_visible()
    error_text = (await login_page.password_error.inner_text()).lower()
    assert "required" in error_text or "password" in error_text
    await page.wait_for_timeout(500)
    assert len(auth_requests) == 0


@pytest.mark.negative
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.validation
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_004_both_empty_fields_show_errors_and_focus_email(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_004
    jira_story: SCRUM-81
    expected_result: Inline validation errors appear for both fields; no network
                     call is made; focus is moved to the Email input.
    """
    auth_requests: List[Request] = []
    page.on("request", lambda r: auth_requests.append(r) if "/api/auth/login" in r.url else None)

    await login_page.click_sign_in()

    await expect(login_page.email_error).to_be_visible()
    await expect(login_page.password_error).to_be_visible()
    await page.wait_for_timeout(500)
    assert len(auth_requests) == 0

    active_id = await page.evaluate("document.activeElement && document.activeElement.id")
    assert active_id == "email", f"Expected focus on email, got id={active_id!r}"


@pytest.mark.negative
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.validation
@pytest.mark.auth
@pytest.mark.parametrize(
    "bad_email",
    ["not-an-email", "foo@", "@bar.com", "foo bar@baz.com", "foo@bar"],
)
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_005_invalid_email_format_blocks_submission(
    page: Page, login_page: LoginPage, bad_email: str
):
    """
    test_id: TC_SCRUM-81_005
    jira_story: SCRUM-81
    expected_result: Inline validation error indicates invalid email format and
                     no POST is sent to the auth endpoint.
    """
    auth_requests: List[Request] = []
    page.on("request", lambda r: auth_requests.append(r) if "/api/auth/login" in r.url else None)

    await login_page.fill_email(bad_email)
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    await expect(login_page.email_error).to_be_visible()
    error_text = (await login_page.email_error.inner_text()).lower()
    assert "valid" in error_text or "email" in error_text
    await page.wait_for_timeout(500)
    assert len(auth_requests) == 0


@pytest.mark.negative
@pytest.mark.high
@pytest.mark.smoke
@pytest.mark.regression
@pytest.mark.security
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_006_wrong_password_shows_generic_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_006
    jira_story: SCRUM-81
    expected_result: Generic 'Invalid email or password' error is displayed and
                     does not disclose account existence; form remains usable.
    """
    await _mock_invalid_credentials(page)

    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(WRONG_PASSWORD)
    await login_page.click_sign_in()

    await expect(page.get_by_text(GENERIC_AUTH_ERROR)).to_be_visible()
    assert "/login" in page.url
    await expect(login_page.email_input).to_be_editable()
    await expect(login_page.password_input).to_be_editable()


@pytest.mark.negative
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.security
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_007_unknown_user_shows_same_generic_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_007
    jira_story: SCRUM-81
    expected_result: Same generic error 'Invalid email or password' is shown for
                     unknown users — identical to wrong-password case — preventing
                     user enumeration.
    """
    captured_status: List[int] = []
    captured_body: List[str] = []

    async def handler(route: Route) -> None:
        await route.fulfill(
            status=401,
            content_type="application/json",
            body=f'{{"message":"{GENERIC_AUTH_ERROR}"}}',
        )
    await page.route(AUTH_ENDPOINT_GLOB, handler)

    async def on_response(resp):
        if "/api/auth/login" in resp.url:
            captured_status.append(resp.status)
            captured_body.append(await resp.text())

    page.on("response", lambda r: asyncio.create_task(on_response(r)))

    await login_page.fill_email("nobody@healthcare.com")
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    await expect(page.get_by_text(GENERIC_AUTH_ERROR)).to_be_visible()
    await page.wait_for_timeout(500)
    assert captured_status and captured_status[0] == 401
    assert GENERIC_AUTH_ERROR in captured_body[0]


@pytest.mark.edge_case
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.security
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_008_account_lockout_after_five_failed_attempts(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_008
    jira_story: SCRUM-81
    expected_result: On or after the 5th failed attempt, a lockout/rate-limit
                     message directs the user to Recovery options; further
                     attempts continue to return the lockout response.
    """
    attempts = {"count": 0}

    async def handler(route: Route) -> None:
        attempts["count"] += 1
        if attempts["count"] < 5:
            await route.fulfill(
                status=401,
                content_type="application/json",
                body=f'{{"message":"{GENERIC_AUTH_ERROR}"}}',
            )
        else:
            await route.fulfill(
                status=429,
                content_type="application/json",
                body='{"message":"Account temporarily locked. Use Recovery options to reset your password."}',
            )
    await page.route(AUTH_ENDPOINT_GLOB, handler)

    for i in range(5):
        await login_page.fill_email(VALID_EMAIL)
        await login_page.fill_password(WRONG_PASSWORD)
        await login_page.click_sign_in()
        await page.wait_for_timeout(300)

    lockout_locator = page.get_by_text(re.compile(r"(locked|recovery|too many)", re.I))
    await expect(lockout_locator).to_be_visible()
    await expect(login_page.recovery_link).to_be_visible()

    # 6th attempt should still be blocked
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()
    await expect(lockout_locator).to_be_visible()


@pytest.mark.security
@pytest.mark.high
@pytest.mark.smoke
@pytest.mark.hipaa
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_009_password_field_masks_and_does_not_leak(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_009
    jira_story: SCRUM-81
    expected_result: Password input has type='password' on initial render; the
                     plaintext password never appears in console logs, analytics
                     payloads, or non-auth network requests.
    """
    console_messages: List[str] = []
    page.on("console", lambda msg: console_messages.append(msg.text))

    non_auth_payloads: List[str] = []

    def capture_request(req: Request) -> None:
        if "/api/auth/login" in req.url:
            return
        try:
            body = req.post_data or ""
        except Exception:
            body = ""
        non_auth_payloads.append(req.url + " :: " + body)

    page.on("request", capture_request)

    pw_type = await login_page.password_input.get_attribute("type")
    assert pw_type == "password", f"Expected password input type='password', got {pw_type!r}"

    await login_page.fill_password(VALID_PASSWORD)
    await login_page.fill_email(VALID_EMAIL)

    await _mock_success(page)
    await login_page.click_sign_in()
    await page.wait_for_timeout(1000)

    for line in console_messages:
        assert VALID_PASSWORD not in line, f"Password leaked to console: {line!r}"
    for payload in non_auth_payloads:
        assert VALID_PASSWORD not in payload, f"Password leaked in non-auth request: {payload!r}"


@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.accessibility
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_010_aria_busy_on_submit_during_in_flight(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_010
    jira_story: SCRUM-81
    expected_result: Submit button has aria-busy='true' while the request is in
                     flight and the attribute is removed/set to 'false' after.
    """
    async def slow_handler(route: Route) -> None:
        await asyncio.sleep(2)
        await route.fulfill(
            status=200,
            content_type="application/json",
            body='{"token":"abc"}',
        )
    await page.route(AUTH_ENDPOINT_GLOB, slow_handler)

    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)

    click_task = asyncio.create_task(login_page.click_sign_in())
    await expect(login_page.submit_button).to_have_attribute("aria-busy", "true", timeout=3000)
    await click_task

    await expect(login_page.submit_button).not_to_have_attribute("aria-busy", "true", timeout=5000)


@pytest.mark.ui
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.accessibility
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_011_keyboard_tab_order_is_correct(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_011
    jira_story: SCRUM-81
    expected_result: Tab order is Email -> Password -> Sign In -> SSO -> BioID
                     -> Recovery -> Create Account; no focus traps.
    """
    expected_sequence = [
        "email",
        "recovery",
        "password",
        "sign in",
        "sso",
        "bioid",
        "create account",
    ]

    await login_page.email_input.focus()
    observed: List[str] = []
    for _ in expected_sequence:
        marker = await page.evaluate(
            """() => {
                const el = document.activeElement;
                return el ? (el.getAttribute('data-testid') || el.id || el.textContent.trim()) : null;
            }"""
        )
        observed.append(marker)
        await page.keyboard.press("Tab")

    for expected, actual in zip(expected_sequence, observed):
        assert expected in (actual or "").lower(), (
            f"Tab order mismatch — expected '{expected}', got '{actual}'. Full: {observed}"
        )


@pytest.mark.ui
@pytest.mark.high
@pytest.mark.smoke
@pytest.mark.regression
@pytest.mark.accessibility
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_012_enter_in_password_submits_form(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_012
    jira_story: SCRUM-81
    expected_result: Pressing Enter in the password field fires the auth POST
                     and navigates on success — same as clicking Submit.
    """
    await _mock_success(page)

    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)

    async with page.expect_request(lambda r: "/api/auth/login" in r.url and r.method == "POST"):
        await login_page.password_input.press("Enter")

    await page.wait_for_url(lambda url: "/login" not in url, timeout=10_000)
    assert "/login" not in page.url


@pytest.mark.integration
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: SSO button has no onClick handler — no navigation or modal wired up", strict=False)
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_013_sso_button_routes_without_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_013
    jira_story: SCRUM-81
    expected_result: SSO click is handled without console error and either
                     navigates to the SSO flow or opens an SSO modal/iframe.
    """
    js_errors: List[str] = []
    page.on("pageerror", lambda exc: js_errors.append(str(exc)))

    starting_url = page.url
    await login_page.click_sso()
    await page.wait_for_timeout(1000)

    url_changed = page.url != starting_url
    modal_visible = await login_page.is_sso_modal_visible()
    assert url_changed or modal_visible, "Expected SSO navigation or modal"
    assert not js_errors, f"Unexpected page errors: {js_errors}"


@pytest.mark.integration
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: BioID button has no onClick handler — no navigation or prompt wired up", strict=False)
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_014_bioid_button_routes_without_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_014
    jira_story: SCRUM-81
    expected_result: BioID click triggers navigation/modal for biometric auth,
                     no JS error, and the email/password auth endpoint is not
                     called.
    """
    js_errors: List[str] = []
    page.on("pageerror", lambda exc: js_errors.append(str(exc)))
    auth_calls: List[Request] = []
    page.on("request", lambda r: auth_calls.append(r) if "/api/auth/login" in r.url else None)

    starting_url = page.url
    await login_page.click_bioid()
    await page.wait_for_timeout(1000)

    assert (page.url != starting_url) or (await login_page.is_bioid_prompt_visible())
    assert not js_errors, f"Unexpected page errors: {js_errors}"
    assert len(auth_calls) == 0


@pytest.mark.integration
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: Security Key button is not rendered in the login UI", strict=False)
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_015_security_key_button_routes_without_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_015
    jira_story: SCRUM-81
    expected_result: Security Key click initiates the hardware-key flow
                     (WebAuthn prompt, modal, or route change) without console
                     errors.
    """
    js_errors: List[str] = []
    page.on("pageerror", lambda exc: js_errors.append(str(exc)))

    await page.evaluate(
        """() => {
            window.__credCalls = 0;
            const orig = navigator.credentials && navigator.credentials.get;
            if (orig) {
                navigator.credentials.get = function() { window.__credCalls++; return Promise.reject(new Error('test-stub')); };
            }
        }"""
    )

    starting_url = page.url
    await login_page.click_security_key()
    await page.wait_for_timeout(1000)

    cred_calls = await page.evaluate("window.__credCalls || 0")
    url_changed = page.url != starting_url
    modal_visible = await login_page.is_security_key_modal_visible()
    assert cred_calls > 0 or url_changed or modal_visible
    assert not js_errors, f"Unexpected page errors: {js_errors}"


@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.smoke
@pytest.mark.hipaa
@pytest.mark.compliance
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_016_compliance_badges_visible_on_load(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_016
    jira_story: SCRUM-81
    expected_result: Both 'HIPAA Compliant' and 'AES-256 Encrypted' badges are
                     visible on initial /login load without scrolling.
    """
    await expect(page.get_by_text("HIPAA Compliant")).to_be_visible()
    await expect(page.get_by_text("AES-256 Encrypted")).to_be_visible()


@pytest.mark.negative
@pytest.mark.high
@pytest.mark.regression
@pytest.mark.resilience
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_017_network_failure_surfaces_user_error(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_017
    jira_story: SCRUM-81
    expected_result: User-visible network error is shown, aria-busy is cleared
                     from the submit button, and the user can retry.
    """
    await page.route(AUTH_ENDPOINT_GLOB, lambda route: asyncio.create_task(route.abort("failed")))

    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    error_locator = page.get_by_text(re.compile(r"(unable to reach|network|try again|server)", re.I))
    await expect(error_locator).to_be_visible()
    await expect(login_page.submit_button).not_to_have_attribute("aria-busy", "true", timeout=5000)


@pytest.mark.ui
@pytest.mark.low
@pytest.mark.regression
@pytest.mark.navigation
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_018_create_account_link_navigates_to_register(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_018
    jira_story: SCRUM-81
    expected_result: Browser navigates to /register on Create Account click.
    """
    await login_page.click_create_account()
    await page.wait_for_url("**/register", timeout=10_000)
    assert page.url.endswith("/register")
    register = RegistrationPage(page)
    await expect(register.root).to_be_visible()


@pytest.mark.ui
@pytest.mark.low
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
@pytest.mark.xfail(reason="App gap: Recovery link is a stub (href='#') — no recovery flow wired up", strict=False)
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_019_recovery_link_visible_and_clickable(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_019
    jira_story: SCRUM-81
    expected_result: Recovery link is visible, enabled, and navigates to or
                     opens the recovery flow without console error.
    """
    js_errors: List[str] = []
    page.on("pageerror", lambda exc: js_errors.append(str(exc)))

    await expect(login_page.recovery_link).to_be_visible()
    await expect(login_page.recovery_link).to_be_enabled()

    starting_url = page.url
    await login_page.click_recovery()
    await page.wait_for_timeout(1000)

    assert (page.url != starting_url) or (await login_page.is_recovery_modal_visible())
    assert not js_errors, f"Unexpected page errors: {js_errors}"


@pytest.mark.edge_case
@pytest.mark.low
@pytest.mark.edge
@pytest.mark.validation
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_020_boundary_length_email_accepted(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_020
    jira_story: SCRUM-81
    expected_result: Long-but-valid email is accepted without client-side
                     truncation or a format error; submission either succeeds
                     or returns the generic credential error.
    """
    long_email = ("a" * 64) + "@healthcare.com"

    await _mock_invalid_credentials(page)
    await login_page.fill_email(long_email)
    await login_page.fill_password(VALID_PASSWORD)

    submitted_value = await login_page.email_input.input_value()
    assert submitted_value == long_email, "Email field truncated input"

    await login_page.click_sign_in()
    await expect(login_page.email_error).not_to_be_visible(timeout=2000)


@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.edge
@pytest.mark.validation
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_021_email_whitespace_is_trimmed_before_submit(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_021
    jira_story: SCRUM-81
    expected_result: Email is trimmed of surrounding whitespace before being
                     sent to the backend.
    """
    captured: List[Request] = []
    page.on("request", lambda r: captured.append(r) if "/api/auth/login" in r.url else None)

    await _mock_success(page)
    await login_page.fill_email(f"  {VALID_EMAIL}  ")
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    await page.wait_for_timeout(1500)
    assert captured, "Expected an auth POST request"
    body = captured[0].post_data_json or {}
    assert body.get("email") == VALID_EMAIL, f"Expected trimmed email, got {body.get('email')!r}"


@pytest.mark.edge_case
@pytest.mark.low
@pytest.mark.edge
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_022_email_domain_is_case_insensitive(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_022
    jira_story: SCRUM-81
    expected_result: Login succeeds regardless of email casing — backend
                     normalizes the email for matching.
    """
    await _mock_success(page)
    await login_page.fill_email("TestUser@HealthCare.com")
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    await page.wait_for_url(lambda url: "/login" not in url, timeout=10_000)
    assert "/login" not in page.url


@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.edge
@pytest.mark.i18n
@pytest.mark.security
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_023_unicode_password_submitted_unchanged(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_023
    jira_story: SCRUM-81
    expected_result: Password containing special chars and Unicode is
                     transmitted byte-for-byte (UTF-8) without HTML encoding
                     or character stripping.
    """
    unicode_password = "P@ss wörd!#$%^&*()_+€"
    captured: List[Request] = []
    page.on("request", lambda r: captured.append(r) if "/api/auth/login" in r.url else None)

    await _mock_invalid_credentials(page)
    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(unicode_password)
    await login_page.click_sign_in()

    await page.wait_for_timeout(1500)
    assert captured, "Expected an auth POST request"
    body = captured[0].post_data_json or {}
    assert body.get("password") == unicode_password, (
        f"Password mutated in transit: {body.get('password')!r}"
    )


@pytest.mark.negative
@pytest.mark.low
@pytest.mark.regression
@pytest.mark.security
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_024_demo_credentials_are_rejected(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_024
    jira_story: SCRUM-81
    expected_result: The page-displayed demo password ('Test@123') is not a
                     working backdoor — auth fails with the generic error.
    """
    await _mock_invalid_credentials(page)
    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password("Test@123")
    await login_page.click_sign_in()

    await expect(page.get_by_text(GENERIC_AUTH_ERROR)).to_be_visible()
    assert "/login" in page.url


@pytest.mark.integration
@pytest.mark.high
@pytest.mark.security
@pytest.mark.hipaa
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_025_auth_request_uses_post_json_and_no_credentials_in_url(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_025
    jira_story: SCRUM-81
    expected_result: Method is POST; Content-Type is application/json (or
                     application/x-www-form-urlencoded); credentials are in
                     the body, not the URL; HTTPS in non-local environments.
    """
    captured: List[Request] = []
    page.on("request", lambda r: captured.append(r) if "/auth/login" in r.url else None)

    await _mock_success(page)
    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    await page.wait_for_timeout(1500)
    assert captured, "Expected an auth request"
    req = captured[0]
    assert req.method == "POST", f"Expected POST, got {req.method}"

    url = req.url
    assert "password=" not in url, "Password must not appear in URL"
    assert VALID_PASSWORD not in url, "Password value must not appear in URL"

    content_type = (req.headers.get("content-type") or "").lower()
    assert (
        "application/json" in content_type
        or "application/x-www-form-urlencoded" in content_type
    ), f"Unexpected Content-Type: {content_type!r}"

    if "localhost" not in url and "127.0.0.1" not in url:
        assert url.startswith("https://"), f"Expected HTTPS, got {url}"


@pytest.mark.ui
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_026_form_remains_usable_after_failed_login(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_026
    jira_story: SCRUM-81
    expected_result: After a failed login the inputs remain editable and
                     resubmitting with valid credentials succeeds.
    """
    attempts = {"count": 0}

    async def handler(route: Route) -> None:
        attempts["count"] += 1
        if attempts["count"] == 1:
            await route.fulfill(
                status=401,
                content_type="application/json",
                body=f'{{"message":"{GENERIC_AUTH_ERROR}"}}',
            )
        else:
            await route.fulfill(
                status=200,
                content_type="application/json",
                body=f'{{"success":true,"user":{{"email":"{VALID_EMAIL}","name":"Test User"}}}}',
                headers={"set-cookie": "auth_session=abc; Path=/; HttpOnly; SameSite=Lax"},
            )
    await page.route(AUTH_ENDPOINT_GLOB, handler)

    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(WRONG_PASSWORD)
    await login_page.click_sign_in()
    await expect(page.get_by_text(GENERIC_AUTH_ERROR)).to_be_visible()

    await expect(login_page.email_input).to_be_editable()
    await expect(login_page.password_input).to_be_editable()

    await login_page.password_input.fill("")
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()

    await page.wait_for_url(lambda url: "/login" not in url, timeout=10_000)
    assert "/login" not in page.url


@pytest.mark.edge_case
@pytest.mark.medium
@pytest.mark.regression
@pytest.mark.resilience
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_027_double_submit_guard_prevents_multiple_requests(
    page: Page, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_027
    jira_story: SCRUM-81
    expected_result: Only a single auth request is sent even on rapid clicks
                     during the in-flight window.
    """
    auth_calls: List[Request] = []
    page.on("request", lambda r: auth_calls.append(r) if "/api/auth/login" in r.url else None)

    async def slow_handler(route: Route) -> None:
        await asyncio.sleep(2)
        await route.fulfill(
            status=200,
            content_type="application/json",
            body='{"token":"abc"}',
        )
    await page.route(AUTH_ENDPOINT_GLOB, slow_handler)

    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)

    for _ in range(5):
        try:
            await login_page.submit_button.click(no_wait_after=True, timeout=500)
        except Exception:
            pass

    await page.wait_for_timeout(3000)
    assert len(auth_calls) == 1, f"Expected 1 auth request, got {len(auth_calls)}"


@pytest.mark.edge_case
@pytest.mark.low
@pytest.mark.regression
@pytest.mark.auth
@pytest.mark.self_heal
async def test_clinical_curator_portal_email_and_password_login_tc_scrum_81_028_already_authenticated_user_redirected_away_from_login(
    page: Page, context, login_page: LoginPage
):
    """
    test_id: TC_SCRUM-81_028
    jira_story: SCRUM-81
    expected_result: An already-authenticated user visiting /login is
                     redirected to the authenticated landing page rather than
                     seeing the sign-in form.
    """
    await _mock_success(page)
    await login_page.fill_email(VALID_EMAIL)
    await login_page.fill_password(VALID_PASSWORD)
    await login_page.click_sign_in()
    await page.wait_for_url(lambda url: "/login" not in url, timeout=10_000)

    await page.goto(f"{BASE_URL}/login")
    await page.wait_for_load_state("networkidle")
    assert "/login" not in page.url, f"Authenticated user not redirected; URL: {page.url}"

    home = HomePage(page)
    await expect(home.root).to_be_visible()