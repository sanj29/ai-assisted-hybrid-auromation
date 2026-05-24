from playwright.async_api import Page, Locator


class LoginPage:
    LOCATORS = {
        "email_input": "#email",
        "password_input": "#password",
        "submit_button": "form button[type='submit']",
        "email_error": "div.space-y-2:has(input#email) .text-red-600",
        "password_error": "div.space-y-2:has(input#password) .text-red-600",
        "sso_button": "form button[type='button']:has-text('SSO')",
        "bioid_button": "form button[type='button']:has-text('BioID')",
        "security_key_button": "form button[type='button']:has-text('Security Key')",
        "create_account_link": "a[href='/register']",
        "recovery_link": "a:has-text('Recovery options')",
        "sso_modal": "[role='dialog']:has-text('SSO'), [role='alertdialog']:has-text('SSO')",
        "bioid_prompt": "[role='dialog']:has-text('BioID'), [role='alertdialog']:has-text('BioID')",
        "security_key_modal": "[role='dialog']:has-text('Security Key'), [role='alertdialog']:has-text('Security Key')",
        "recovery_modal": "[role='dialog']:has-text('Recovery'), [role='alertdialog']:has-text('Recovery')",
    }

    def __init__(self, page: Page):
        self.page = page

    @property
    def email_input(self) -> Locator:
        return self.page.locator(self.LOCATORS["email_input"])

    @property
    def password_input(self) -> Locator:
        return self.page.locator(self.LOCATORS["password_input"])

    @property
    def submit_button(self) -> Locator:
        return self.page.locator(self.LOCATORS["submit_button"])

    @property
    def email_error(self) -> Locator:
        return self.page.locator(self.LOCATORS["email_error"])

    @property
    def password_error(self) -> Locator:
        return self.page.locator(self.LOCATORS["password_error"])

    @property
    def recovery_link(self) -> Locator:
        return self.page.locator(self.LOCATORS["recovery_link"])

    async def navigate(self, base_url: str):
        await self.page.goto(f"{base_url}/login")

    async def goto(self, url: str):
        await self.page.goto(url)

    async def fill_email(self, email: str):
        await self.email_input.fill(email)

    async def fill_password(self, password: str):
        await self.password_input.fill(password)

    async def click_sign_in(self):
        await self.submit_button.click()

    async def login(self, email: str, password: str):
        await self.fill_email(email)
        await self.fill_password(password)
        await self.click_sign_in()

    async def click_sso(self):
        await self.page.locator(self.LOCATORS["sso_button"]).click()

    async def click_bioid(self):
        await self.page.locator(self.LOCATORS["bioid_button"]).click()

    async def click_security_key(self):
        await self.page.locator(self.LOCATORS["security_key_button"]).click()

    async def click_create_account(self):
        await self.page.locator(self.LOCATORS["create_account_link"]).click()

    async def click_recovery(self):
        await self.recovery_link.click()

    async def is_sso_modal_visible(self) -> bool:
        return await self.page.locator(self.LOCATORS["sso_modal"]).is_visible()

    async def is_bioid_prompt_visible(self) -> bool:
        return await self.page.locator(self.LOCATORS["bioid_prompt"]).is_visible()

    async def is_security_key_modal_visible(self) -> bool:
        return await self.page.locator(self.LOCATORS["security_key_modal"]).is_visible()

    async def is_recovery_modal_visible(self) -> bool:
        return await self.page.locator(self.LOCATORS["recovery_modal"]).is_visible()
