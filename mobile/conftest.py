"""
mobile/conftest.py
pytest fixtures for mobile testing:
  - native_android_driver  → Appium UiAutomator2
  - native_ios_driver      → Appium XCUITest
  - hybrid_android_driver  → Appium + Playwright CDP (WebView)
  - hybrid_ios_driver      → Appium + Playwright CDP (WebView)
  - mobile_driver          → reads MOBILE_PLATFORM + MOBILE_APP_TYPE env vars

All drivers perform auto-screenshot on failure and quit cleanly after each test.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from mobile.driver_factory import DriverFactory, MobileDriver, Platform, AppType
from config import config

# ── Screenshot helper ─────────────────────────────────────────────────────────

SCREENSHOT_DIR = Path(config.reports_dir) / "mobile_screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


def _save_screenshot(driver: MobileDriver, test_name: str):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = test_name.replace("/", "_").replace("::", "__")[:80]
    path = SCREENSHOT_DIR / f"{safe}_{ts}.png"
    try:
        driver.screenshot(str(path))
        print(f"\n📸 Screenshot: {path}")
    except Exception as e:
        print(f"\n⚠ Screenshot failed: {e}")


def _driver_fixture(platform: Platform, app_type: AppType):
    """Factory that returns a scoped pytest fixture for a given platform/app_type."""

    @pytest.fixture
    def _fixture(request):
        driver = DriverFactory.create(platform, app_type)
        yield driver
        # Screenshot on failure
        if request.node.rep_call.failed if hasattr(request.node, "rep_call") else False:
            _save_screenshot(driver, request.node.nodeid)
        driver.quit()

    return _fixture


# ── Shared hook ───────────────────────────────────────────────────────────────

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


# ── pytest_configure: register markers ───────────────────────────────────────

def pytest_configure(config_obj):
    config_obj.addinivalue_line("markers", "android: Android-specific tests")
    config_obj.addinivalue_line("markers", "ios:     iOS-specific tests")
    config_obj.addinivalue_line("markers", "native:  Native app tests (Appium only)")
    config_obj.addinivalue_line("markers", "hybrid:  Hybrid app tests (Appium + Playwright)")
    config_obj.addinivalue_line("markers", "webview: Tests that run inside a WebView")
    config_obj.addinivalue_line("markers", "smoke:   Smoke tests")
    config_obj.addinivalue_line("markers", "regression: Regression tests")
    config_obj.addinivalue_line("markers", "self_heal: Eligible for AI self-healing")


# ── Native fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def native_android_driver(request) -> MobileDriver:
    """Appium UiAutomator2 driver for Android native app testing."""
    driver = DriverFactory.create(Platform.ANDROID, AppType.NATIVE)
    yield driver
    if getattr(getattr(request.node, "rep_call", None), "failed", False):
        _save_screenshot(driver, request.node.nodeid)
    driver.quit()


@pytest.fixture
def native_ios_driver(request) -> MobileDriver:
    """Appium XCUITest driver for iOS native app testing."""
    driver = DriverFactory.create(Platform.IOS, AppType.NATIVE)
    yield driver
    if getattr(getattr(request.node, "rep_call", None), "failed", False):
        _save_screenshot(driver, request.node.nodeid)
    driver.quit()


# ── Hybrid fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def hybrid_android_driver(request) -> MobileDriver:
    """
    Appium driver for Android hybrid apps.
    Call driver.switch_to_webview() then driver.attach_playwright_to_webview()
    to get a Playwright Page for the embedded WebView.
    """
    driver = DriverFactory.create(Platform.ANDROID, AppType.HYBRID)
    yield driver
    if getattr(getattr(request.node, "rep_call", None), "failed", False):
        _save_screenshot(driver, request.node.nodeid)
    driver.quit()


@pytest.fixture
def hybrid_ios_driver(request) -> MobileDriver:
    """
    Appium driver for iOS hybrid apps (WKWebView).
    Call driver.switch_to_webview() then driver.attach_playwright_to_webview()
    to get a Playwright Page for the embedded WebView.
    """
    driver = DriverFactory.create(Platform.IOS, AppType.HYBRID)
    yield driver
    if getattr(getattr(request.node, "rep_call", None), "failed", False):
        _save_screenshot(driver, request.node.nodeid)
    driver.quit()


# ── Generic fixture (reads env vars) ─────────────────────────────────────────

@pytest.fixture
def mobile_driver(request) -> MobileDriver:
    """
    Generic driver fixture — reads MOBILE_PLATFORM and MOBILE_APP_TYPE env vars.

    MOBILE_PLATFORM = android | ios
    MOBILE_APP_TYPE = native | hybrid
    """
    driver = DriverFactory.create_from_env()
    yield driver
    if getattr(getattr(request.node, "rep_call", None), "failed", False):
        _save_screenshot(driver, request.node.nodeid)
    driver.quit()


# ── Playwright WebView fixture (for hybrid tests) ─────────────────────────────

@pytest.fixture
def webview_page(hybrid_android_driver: MobileDriver):
    """
    Switch into Android WebView and return a Playwright Page.
    Use this for hybrid tests that primarily exercise the web layer.
    """
    hybrid_android_driver.switch_to_webview()
    page = hybrid_android_driver.attach_playwright_to_webview()
    yield page
    hybrid_android_driver.switch_to_native()


@pytest.fixture
def ios_webview_page(hybrid_ios_driver: MobileDriver):
    """
    Switch into iOS WKWebView and return a Playwright Page.
    """
    hybrid_ios_driver.switch_to_webview()
    page = hybrid_ios_driver.attach_playwright_to_webview()
    yield page
    hybrid_ios_driver.switch_to_native()
