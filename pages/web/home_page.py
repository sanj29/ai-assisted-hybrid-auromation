from playwright.async_api import Page, expect


class HomePage:
    LOCATORS = {
        "root": "h1:has-text('Welcome')",
        "welcome_heading": "h1",
        "user_menu": "[data-testid='user-menu']",
    }

    def __init__(self, page: Page):
        self.page = page

    @property
    def root(self):
        return self.page.locator(self.LOCATORS["root"])

    async def is_loaded(self) -> bool:
        return await self.page.locator(self.LOCATORS["welcome_heading"]).is_visible()
