"""
conftest.py - Shared fixtures for AI-generated Playwright test suite.
Auto-generated as part of the QA Automation Framework.
"""
import json
import os
import pytest
from datetime import datetime
from pathlib import Path
from playwright.sync_api import Page, BrowserContext, Browser, Playwright


# ─── Configuration ───────────────────────────────────────────────

BASE_URL = os.getenv("BASE_URL", "http://localhost:3000")
SCREENSHOT_DIR = Path("reports/screenshots")
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


# ─── Pytest Configuration ────────────────────────────────────────

def pytest_configure(config):
    config.addinivalue_line("markers", "smoke: smoke tests")
    config.addinivalue_line("markers", "regression: regression tests")
    config.addinivalue_line("markers", "positive: positive test cases")
    config.addinivalue_line("markers", "negative: negative test cases")
    config.addinivalue_line("markers", "edge_case: edge and boundary cases")
    config.addinivalue_line("markers", "ui: UI/visual tests")
    config.addinivalue_line("markers", "integration: integration tests")
    config.addinivalue_line("markers", "high: high priority")
    config.addinivalue_line("markers", "medium: medium priority")
    config.addinivalue_line("markers", "low: low priority")
    config.addinivalue_line("markers", "self_heal: eligible for self-healing")


# ─── Browser Fixtures ────────────────────────────────────────────

@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {
        **browser_context_args,
        "viewport": {"width": 1280, "height": 720},
        "record_video_dir": "reports/videos" if os.getenv("RECORD_VIDEO") else None,
        "ignore_https_errors": True,
    }


@pytest.fixture
def base_url() -> str:
    return BASE_URL


# ─── Screenshot on Failure ───────────────────────────────────────

@pytest.fixture(autouse=True)
def screenshot_on_failure(request, page: Page):
    """Automatically capture screenshot on test failure."""
    yield
    if request.node.rep_call.failed if hasattr(request.node, "rep_call") else False:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        test_name = request.node.name.replace("/", "_")[:80]
        path = SCREENSHOT_DIR / f"{test_name}_{timestamp}.png"
        try:
            page.screenshot(path=str(path), full_page=True)
            print(f"\nScreenshot: {path}")
        except Exception:
            pass


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, "rep_" + rep.when, rep)


# ─── Authenticated Page ──────────────────────────────────────────

@pytest.fixture
def authenticated_page(page: Page) -> Page:
    """Returns a page that is already logged in."""
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Email").fill(os.getenv("TEST_USER_EMAIL", "test@example.com"))
    page.get_by_label("Password").fill(os.getenv("TEST_USER_PASSWORD", "TestPass123!"))
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url(f"{BASE_URL}/dashboard")
    return page


# ─── API Client ──────────────────────────────────────────────────

@pytest.fixture
def api_client(page: Page):
    """Simple API client using Playwright's request context."""
    import requests
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {os.getenv('API_TOKEN', '')}",
    })
    session.base_url = f"{BASE_URL}/api"
    return session


# ─── Test Data Factory ───────────────────────────────────────────

class TestDataFactory:
    @staticmethod
    def user(suffix: str = "") -> dict:
        ts = datetime.now().strftime("%H%M%S")
        return {
            "email": f"test.user{suffix}{ts}@qa-auto.test",
            "password": "SecurePass123!",
            "firstName": "QA",
            "lastName": f"User{suffix}"
        }

    @staticmethod
    def product() -> dict:
        return {"name": "Test Product", "price": 29.99, "sku": "TEST-001"}

    @staticmethod
    def address() -> dict:
        return {
            "line1": "123 Test Street",
            "city": "Test City",
            "state": "CA",
            "zip": "94102",
            "country": "US"
        }

    @staticmethod
    def card() -> dict:
        return {
            "number": "4111111111111111",
            "expiry": "12/28",
            "cvv": "123",
            "name": "QA Test User"
        }


@pytest.fixture
def test_data():
    return TestDataFactory()
