"""
mobile/driver_factory.py
Unified Appium driver factory for:
  - Android Native  (UiAutomator2)
  - iOS Native      (XCUITest)
  - Android Hybrid  (UiAutomator2 + Playwright CDP into WebView)
  - iOS Hybrid      (XCUITest + Playwright CDP into WebView)

Usage:
    from mobile.driver_factory import DriverFactory, Platform, AppType

    driver = DriverFactory.create(Platform.ANDROID, AppType.NATIVE)
    driver = DriverFactory.create(Platform.IOS, AppType.HYBRID)
"""

from __future__ import annotations

import sys
import time
from enum import Enum
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config

try:
    from appium import webdriver as appium_webdriver
    from appium.options import (
        UiAutomator2Options,
        XCUITestOptions,
    )
    from appium.webdriver.common.appiumby import AppiumBy
    HAS_APPIUM = True
except ImportError:
    HAS_APPIUM = False

try:
    from playwright.sync_api import sync_playwright, Browser, Page as PWPage
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False


# ─────────────────────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────────────────────

class Platform(str, Enum):
    ANDROID = "android"
    IOS     = "ios"

class AppType(str, Enum):
    NATIVE = "native"
    HYBRID = "hybrid"   # Appium controls app shell; Playwright enters WebView


# ─────────────────────────────────────────────────────────────
# Capabilities builders
# ─────────────────────────────────────────────────────────────

def _android_native_caps() -> UiAutomator2Options:
    opts = UiAutomator2Options()
    opts.platform_name          = "Android"
    opts.device_name            = config.android_device_name
    opts.platform_version       = config.android_platform_version
    opts.automation_name        = "UiAutomator2"
    opts.no_reset               = False
    opts.full_reset             = False
    opts.new_command_timeout    = 300

    # App source: .apk path OR installed package + activity
    if config.android_app_path:
        opts.app = config.android_app_path
    elif config.android_app_package:
        opts.app_package  = config.android_app_package
        opts.app_activity = config.android_app_activity

    # Speeds up Android startup
    opts.skip_device_initialization  = True
    opts.skip_server_installation     = False
    opts.uiautomator2_server_launch_timeout = 60000
    return opts


def _android_hybrid_caps() -> UiAutomator2Options:
    opts = _android_native_caps()
    # Enable ChromeDriver for WebView access
    opts.chromedriver_autodownload        = True
    opts.recreate_chrome_driver_sessions  = True
    # Enable CDP so Playwright can connect via chromium.connect_over_cdp()
    opts.additional_capabilities({
        "goog:chromeOptions": {"args": ["--remote-debugging-port=9222"]}
    })
    return opts


def _ios_native_caps() -> XCUITestOptions:
    opts = XCUITestOptions()
    opts.platform_name       = "iOS"
    opts.device_name         = config.ios_device_name
    opts.platform_version    = config.ios_platform_version
    opts.automation_name     = "XCUITest"
    opts.no_reset            = False
    opts.wda_local_port      = config.ios_wda_local_port
    opts.new_command_timeout = 300

    # Real device needs UDID
    if config.ios_udid:
        opts.udid = config.ios_udid

    # App source: .ipa/.app path OR bundle id (pre-installed)
    if config.ios_app_path:
        opts.app = config.ios_app_path
    elif config.ios_bundle_id:
        opts.bundle_id = config.ios_bundle_id

    opts.use_new_wda          = False   # Reuse WDA for speed
    opts.wda_startup_retries  = 3
    return opts


def _ios_hybrid_caps() -> XCUITestOptions:
    opts = _ios_native_caps()
    # Safari / WKWebView debugging via webkit-remote-debugger
    opts.additional_capabilities({
        "webkit:WebRTC":  {"DisableInsecureMediaCapture": True},
        "safariAllowPopups": True,
    })
    return opts


# ─────────────────────────────────────────────────────────────
# Driver factory
# ─────────────────────────────────────────────────────────────

class MobileDriver:
    """
    Wraps an Appium WebDriver with helpers for:
      - context switching (NATIVE_APP ↔ WEBVIEW_*)
      - Playwright CDP attachment for hybrid WebView
      - screenshot on demand
    """

    def __init__(self, driver, platform: Platform, app_type: AppType):
        self.driver    = driver
        self.platform  = platform
        self.app_type  = app_type
        self._pw       = None   # playwright instance (hybrid only)
        self._pw_browser: Optional[Browser] = None
        self._pw_page: Optional[PWPage]     = None

    # ── Context switching ──────────────────────────────────────

    def switch_to_native(self):
        """Switch Appium context back to native app layer."""
        self.driver.switch_to.context("NATIVE_APP")

    def switch_to_webview(self, index: int = 0, wait: float = 5.0) -> str:
        """
        Wait for and switch to a WebView context.
        Returns the context name switched to.
        """
        deadline = time.time() + wait
        while time.time() < deadline:
            contexts = self.driver.contexts
            webviews = [c for c in contexts if config.webview_context_prefix in c]
            if webviews:
                target = webviews[index] if index < len(webviews) else webviews[-1]
                self.driver.switch_to.context(target)
                return target
            time.sleep(0.5)
        raise TimeoutError(
            f"No WebView context found after {wait}s. "
            f"Available: {self.driver.contexts}"
        )

    def list_contexts(self) -> list[str]:
        return self.driver.contexts

    # ── Playwright CDP bridge (hybrid) ─────────────────────────

    def attach_playwright_to_webview(self) -> PWPage:
        """
        For hybrid apps: after switching to WebView context, attach
        Playwright via CDP to get full Playwright API on the web layer.

        Requires the app's WebView to expose a CDP debug port (set in caps).
        Returns a Playwright Page object.
        """
        if not HAS_PLAYWRIGHT:
            raise ImportError("playwright not installed. Run: pip install playwright")

        # Get CDP URL — either from config or via Appium's chromedriver session
        cdp_url = config.playwright_cdp_url
        if not cdp_url:
            # Try to discover via Appium's embedded chromedriver
            try:
                caps = self.driver.capabilities
                cdp_url = caps.get("goog:chromeOptions", {}).get("debuggerAddress", "")
                if cdp_url and not cdp_url.startswith("http"):
                    cdp_url = f"http://{cdp_url}"
            except Exception:
                pass

        if not cdp_url:
            raise RuntimeError(
                "Could not determine CDP URL for WebView. "
                "Set PLAYWRIGHT_CDP_URL env var or ensure chromedriver CDP is exposed."
            )

        import playwright.sync_api as pw_api
        self._pw = sync_playwright().start()
        self._pw_browser = self._pw.chromium.connect_over_cdp(cdp_url)
        contexts = self._pw_browser.contexts
        if contexts:
            pages = contexts[0].pages
            self._pw_page = pages[0] if pages else contexts[0].new_page()
        else:
            ctx = self._pw_browser.new_context()
            self._pw_page = ctx.new_page()

        return self._pw_page

    def playwright_page(self) -> PWPage:
        """Return the active Playwright page (hybrid mode)."""
        if self._pw_page is None:
            raise RuntimeError("Call attach_playwright_to_webview() first.")
        return self._pw_page

    # ── Utilities ──────────────────────────────────────────────

    def screenshot(self, path: str):
        """Save a screenshot regardless of current context."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.driver.save_screenshot(path)

    def quit(self):
        """Clean up Playwright and Appium driver."""
        if self._pw_page:
            try:
                self._pw_page.close()
            except Exception:
                pass
        if self._pw_browser:
            try:
                self._pw_browser.close()
            except Exception:
                pass
        if self._pw:
            try:
                self._pw.stop()
            except Exception:
                pass
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass

    # ── Native element helpers ─────────────────────────────────

    def find(self, by: str, value: str, timeout: int = None):
        """Find native element with optional wait."""
        from appium.webdriver.common.appiumby import AppiumBy
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        wait = timeout or config.explicit_wait
        return WebDriverWait(self.driver, wait).until(
            EC.presence_of_element_located((by, value))
        )

    def tap(self, by: str, value: str, timeout: int = None):
        elem = self.find(by, value, timeout)
        elem.click()
        return elem

    def type_text(self, by: str, value: str, text: str, timeout: int = None):
        elem = self.find(by, value, timeout)
        elem.clear()
        elem.send_keys(text)
        return elem

    def swipe_up(self, duration: int = 800):
        size = self.driver.get_window_size()
        self.driver.swipe(
            start_x=size["width"] // 2,
            start_y=int(size["height"] * 0.8),
            end_x=size["width"] // 2,
            end_y=int(size["height"] * 0.2),
            duration=duration
        )

    def swipe_down(self, duration: int = 800):
        size = self.driver.get_window_size()
        self.driver.swipe(
            start_x=size["width"] // 2,
            start_y=int(size["height"] * 0.2),
            end_x=size["width"] // 2,
            end_y=int(size["height"] * 0.8),
            duration=duration
        )

    def __repr__(self):
        return f"<MobileDriver platform={self.platform} app_type={self.app_type}>"


# ─────────────────────────────────────────────────────────────
# Factory
# ─────────────────────────────────────────────────────────────

class DriverFactory:
    """
    Create MobileDriver instances.

    Examples:
        driver = DriverFactory.create(Platform.ANDROID, AppType.NATIVE)
        driver = DriverFactory.create(Platform.IOS,     AppType.HYBRID)
        driver.switch_to_webview()
        pw_page = driver.attach_playwright_to_webview()
    """

    @staticmethod
    def create(
        platform: Platform,
        app_type: AppType = AppType.NATIVE,
        custom_caps: dict | None = None,
    ) -> MobileDriver:
        if not HAS_APPIUM:
            raise ImportError(
                "Appium Python client not installed.\n"
                "Run: pip install Appium-Python-Client"
            )

        # Build capabilities
        if platform == Platform.ANDROID:
            opts = _android_hybrid_caps() if app_type == AppType.HYBRID else _android_native_caps()
        elif platform == Platform.IOS:
            opts = _ios_hybrid_caps() if app_type == AppType.HYBRID else _ios_native_caps()
        else:
            raise ValueError(f"Unsupported platform: {platform}")

        # Merge any custom capabilities
        if custom_caps:
            for k, v in custom_caps.items():
                opts.set_capability(k, v)

        driver = appium_webdriver.Remote(
            command_executor=config.appium_command_executor,
            options=opts,
        )
        driver.implicitly_wait(config.implicit_wait)

        return MobileDriver(driver, platform, app_type)

    @staticmethod
    def create_from_env() -> MobileDriver:
        """Auto-detect platform and app type from environment variables."""
        platform_str = os.getenv("MOBILE_PLATFORM", "android").lower()
        app_type_str = os.getenv("MOBILE_APP_TYPE", "native").lower()
        platform = Platform(platform_str)
        app_type = AppType(app_type_str)
        return DriverFactory.create(platform, app_type)


import os  # noqa: E402 — needed for create_from_env
