import re
from playwright.async_api import Page, expect


class RegistrationPage:
    LOCATORS = {
        "root": "form:has(input[name='firstName'])",
        "first_name_input": "input[name='firstName']",
        "last_name_input": "input[name='lastName']",
        "email_input": "input[name='email']",
        "medical_id_input": "input[name='medicalId']",
        "password_input": "input[name='password']",
        "confirm_password_input": "input[name='confirmPassword']",
        "terms_checkbox": "input[name='terms']",
        "submit_button": "form button[type='submit']",
        "show_password_toggle": "button[aria-label='Show password']",
        "password_toggle_icon": ".password-toggle-icon",
        "error_message": "[aria-live='polite']",
        "name_error": "div.space-y-1:has(input[name='firstName']) [class*='text-error']",
        "first_name_error": "div.space-y-1:has(input[name='firstName']) [class*='text-error']",
        "last_name_error": "div.space-y-1:has(input[name='lastName']) [class*='text-error']",
        "email_error": "div.space-y-1:has(input[name='email']) [class*='text-error']",
        "password_error": "div.space-y-1:has(input[name='password']) [class*='text-error']",
        "confirm_password_error": "div.space-y-1:has(input[name='confirmPassword']) [class*='text-error']",
    }

    def __init__(self, page: Page):
        self.page = page

    @property
    def root(self):
        return self.page.locator(self.LOCATORS["root"])

    @property
    def first_name_input(self):
        return self.page.locator(self.LOCATORS["first_name_input"])

    @property
    def last_name_input(self):
        return self.page.locator(self.LOCATORS["last_name_input"])

    @property
    def email_input(self):
        return self.page.locator(self.LOCATORS["email_input"])

    @property
    def password_input(self):
        return self.page.locator(self.LOCATORS["password_input"])

    @property
    def confirm_password_input(self):
        return self.page.locator(self.LOCATORS["confirm_password_input"])

    @property
    def submit_button(self):
        return self.page.locator(self.LOCATORS["submit_button"])

    @property
    def show_password_toggle(self):
        return self.page.locator(self.LOCATORS["show_password_toggle"])

    @property
    def error_message(self):
        return self.page.locator(self.LOCATORS["error_message"])

    @property
    def name_error(self):
        return self.page.locator(self.LOCATORS["name_error"])

    @property
    def first_name_error(self):
        return self.page.locator(self.LOCATORS["first_name_error"])

    @property
    def email_error(self):
        return self.page.locator(self.LOCATORS["email_error"])

    @property
    def password_error(self):
        return self.page.locator(self.LOCATORS["password_error"])

    @property
    def confirm_password_error(self):
        return self.page.locator(self.LOCATORS["confirm_password_error"])

    async def navigate(self, base_url: str):
        await self.page.goto(f"{base_url}/register")

    async def fill_first_name(self, value: str):
        await self.first_name_input.fill(value)

    async def fill_last_name(self, value: str):
        await self.last_name_input.fill(value)

    async def fill_email(self, value: str):
        await self.email_input.fill(value)

    async def fill_password(self, value: str):
        await self.password_input.fill(value)

    async def fill_confirm_password(self, value: str):
        await self.confirm_password_input.fill(value)

    async def click_submit(self):
        await self.submit_button.click()

    async def fill_registration_form(
        self,
        first_name: str,
        last_name: str,
        email: str,
        password: str,
        confirm_password: str,
    ):
        await self.fill_first_name(first_name)
        await self.fill_last_name(last_name)
        await self.fill_email(email)
        await self.fill_password(password)
        await self.fill_confirm_password(confirm_password)

    async def submit_registration_form(
        self,
        first_name: str,
        last_name: str,
        email: str,
        password: str,
        confirm_password: str = None,
    ):
        if confirm_password is None:
            confirm_password = password
        await self.fill_registration_form(first_name, last_name, email, password, confirm_password)
        await self.click_submit()

    async def toggle_password_visibility(self):
        await self.show_password_toggle.click()

    async def get_active_element_name(self) -> str:
        return await self.page.evaluate("() => document.activeElement.name")

    async def get_password_input_type(self) -> str:
        return await self.page.get_attribute(self.LOCATORS["password_input"], "type")

    async def get_confirm_password_input_type(self) -> str:
        return await self.page.get_attribute(self.LOCATORS["confirm_password_input"], "type")

    async def get_email_maxlength(self):
        return await self.page.get_attribute(self.LOCATORS["email_input"], "maxlength")

    async def get_first_name_maxlength(self):
        return await self.page.get_attribute(self.LOCATORS["first_name_input"], "maxlength")

    async def set_mobile_viewport(self):
        await self.page.set_viewport_size({"width": 375, "height": 812})

    async def is_submit_disabled(self) -> bool:
        return await self.submit_button.is_disabled()

    async def get_error_message_text(self) -> str:
        return await self.error_message.text_content()

    async def has_no_horizontal_overflow(self) -> bool:
        return await self.page.evaluate("() => document.body.scrollWidth <= window.innerWidth")

    async def assert_successful_registration(self, expected_url_fragment: str = None):
        if expected_url_fragment:
            await expect(self.page).to_have_url(re.compile(expected_url_fragment))
        else:
            await expect(self.page).to_have_url(re.compile(r"/(dashboard|home|login|verify)"))

    async def assert_email_duplicate_error(self):
        await expect(self.email_error).to_be_visible()

    async def assert_required_field_errors(self):
        await expect(self.first_name_error).to_be_visible()
        await expect(self.email_error).to_be_visible()
        await expect(self.password_error).to_be_visible()

    async def assert_confirm_password_error(self):
        await expect(self.confirm_password_error).to_be_visible()

    async def assert_password_error_visible(self):
        await expect(self.password_error).to_be_visible()

    async def assert_first_name_error_visible(self):
        await expect(self.first_name_error).to_be_visible()

    async def assert_email_error_visible(self):
        await expect(self.email_error).to_be_visible()

    async def assert_url_unchanged(self, expected_url_fragment: str = "register"):
        await expect(self.page).to_have_url(re.compile(expected_url_fragment))

    async def assert_submit_disabled(self):
        await expect(self.submit_button).to_be_disabled()

    async def assert_password_type_hidden(self):
        assert await self.get_password_input_type() == "password"

    async def assert_password_type_visible(self):
        assert await self.get_password_input_type() == "text"

    async def assert_no_dialog_on_xss(self, xss_payload: str):
        dialog_fired = {"value": False}

        def handle_dialog(dialog):
            dialog_fired["value"] = True
            dialog.dismiss()

        self.page.on("dialog", handle_dialog)
        await self.fill_first_name(xss_payload)
        await self.click_submit()
        assert not dialog_fired["value"], "XSS dialog was unexpectedly triggered"

    async def assert_no_internal_error_exposed(self):
        disallowed = ["SQL", "stack", "Exception", "server error", "/var/", "/usr/"]
        count = await self.error_message.count()
        text = await self.error_message.text_content() if count > 0 else ""
        for pattern in disallowed:
            assert pattern not in text, f"Internal error '{pattern}' exposed in error message"

    async def assert_loading_state_on_submit(self):
        await self.click_submit()
        await expect(self.submit_button).to_be_disabled()

    async def assert_page_title_contains_register(self):
        title = await self.page.title()
        assert re.search(r"register|sign up", title, re.IGNORECASE)

    async def assert_email_label_visible(self):
        await expect(self.page.locator("label[for='email']")).to_be_visible()

    async def take_screenshot(self, path: str):
        await self.page.screenshot(path=path)


class RegistrationApiHelper:
    def __init__(self, page: Page):
        self.page = page

    async def mock_register_409(self):
        async def handle_route(route):
            await route.fulfill(
                status=409,
                content_type="application/json",
                body='{"error": "Email already exists"}',
            )
        await self.page.route("**/api/auth/register", handle_route)

    async def mock_register_slow(self, delay_ms: int = 2000):
        import asyncio

        async def handle_route(route):
            await asyncio.sleep(delay_ms / 1000)
            await route.continue_()

        await self.page.route("**/api/auth/register", handle_route)

    async def mock_register_success(self):
        async def handle_route(route):
            await route.fulfill(
                status=201,
                content_type="application/json",
                body='{"message": "User created"}',
            )
        await self.page.route("**/api/auth/register", handle_route)

    async def mock_sql_injection_safe_response(self):
        async def handle_route(route):
            await route.fulfill(
                status=400,
                content_type="application/json",
                body='{"error": "Invalid email address"}',
            )
        await self.page.route("**/api/auth/register", handle_route)
