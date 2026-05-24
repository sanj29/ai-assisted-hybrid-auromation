import os
import pytest
import pytest_asyncio
from pathlib import Path
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, expect

from pages.web.login_page import LoginPage
from pages.web.home_page import HomePage
from utils.api_client import ApiClient
from utils.data_factory import DataFactory


SCREENSHOT_DIR = Path("screenshots")
SCREENSHOT_DIR.mkdir(exist_ok=True)


def pytest_configure(config):
    config.addinivalue_line("markers", "smoke: quick sanity checks")
    config.addinivalue_line("markers", "regression: full regression suite")
    config.addinivalue_line("markers", "web: web UI tests")
    config.addinivalue_line("markers", "auth: tests requiring authentication")
    config.addinivalue_line("markers", "slow: long-running tests")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


@pytest.fixture(scope="session")
def base_url() -> str:
    return os.getenv("BASE_URL", "http://localhost:3000")


@pytest_asyncio.fixture(scope="session")
async def playwright_instance():
    async with async_playwright() as pw:
        yield pw


@pytest_asyncio.fixture(scope="session")
async def browser(playwright_instance) -> Browser:
    headless = os.getenv("HEADLESS", "true").lower() == "false"
    browser = await playwright_instance.chromium.launch(headless=headless)
    yield browser
    await browser.close()


@pytest_asyncio.fixture
async def context(browser: Browser, base_url: str) -> BrowserContext:
    ctx = await browser.new_context(
        viewport={"width": 1280, "height": 720},
        base_url=base_url,
        ignore_https_errors=True,
    )
    yield ctx
    await ctx.close()


@pytest_asyncio.fixture
async def page(context: BrowserContext) -> Page:
    page = await context.new_page()
    yield page
    await page.close()


@pytest_asyncio.fixture
async def authenticated_page(page: Page, base_url: str) -> Page:
    username = os.getenv("TEST_USERNAME", "testuser@example.com")
    password = os.getenv("TEST_PASSWORD", "Password123!")
    login_page = LoginPage(page)
    await login_page.navigate(base_url)
    await login_page.login(username, password)
    await expect(page).not_to_have_url(f"{base_url}/login")
    yield page


@pytest_asyncio.fixture(autouse=True)
async def screenshot_on_failure(request, page: Page):
    yield
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call is not None and rep_call.failed:
        try:
            test_name = request.node.name.replace("/", "_").replace("::", "_")
            screenshot_path = SCREENSHOT_DIR / f"{test_name}.png"
            await page.screenshot(path=str(screenshot_path), full_page=True)
        except Exception:
            pass


@pytest.fixture
def api_client(base_url: str) -> ApiClient:
    return ApiClient(base_url=base_url)


@pytest.fixture
def test_data_factory() -> DataFactory:
    return DataFactory()


@pytest.fixture
def login_page(page: Page) -> LoginPage:
    return LoginPage(page)


@pytest.fixture
def home_page(page: Page) -> HomePage:
    return HomePage(page)