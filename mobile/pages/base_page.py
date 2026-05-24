"""
mobile/pages/base_page.py
Base class for mobile Page Objects.
Works for both native Appium elements and hybrid Playwright pages.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import config

try:
    from appium.webdriver.common.appiumby import AppiumBy
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    HAS_APPIUM = True
except ImportError:
    HAS_APPIUM = False

try:
    from playwright.sync_api import Page as PWPage, expect
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False


class MobileBasePage:
    """
    Base page object for native mobile screens.
    All locators are stored in a class-level LOCATORS dict so the
    AI self-healer can patch them without touching method code.

    Locator format: (AppiumBy.*, "selector_string")
    """

    # Override in subclasses — key = logical name, value = (by, value)
    LOCATORS: dict[str, tuple] = {}

    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver.driver, config.explicit_wait) if HAS_APPIUM else None

    def loc(self, name: str) -> tuple:
        """Retrieve a locator by logical name."""
        if name not in self.LOCATORS:
            raise KeyError(f"Locator '{name}' not found in {self.__class__.__name__}.LOCATORS")
        return self.LOCATORS[name]

    def find(self, name: str):
        by, value = self.loc(name)
        return self.wait.until(EC.presence_of_element_located((by, value)))

    def find_all(self, name: str) -> list:
        by, value = self.loc(name)
        return self.driver.driver.find_elements(by, value)

    def tap(self, name: str):
        self.find(name).click()

    def type_text(self, name: str, text: str):
        elem = self.find(name)
        elem.clear()
        elem.send_keys(text)

    def clear_field(self, name: str):
        self.find(name).clear()

    def get_text(self, name: str) -> str:
        return self.find(name).text

    def is_toggled(self, name: str) -> bool:
        """Return True if a switch/checkbox is in the checked state."""
        elem = self.find(name)
        val = elem.get_attribute("checked")
        return str(val).lower() == "true"

    def is_displayed(self, name: str, timeout: int = 5) -> bool:
        try:
            by, value = self.loc(name)
            WebDriverWait(self.driver.driver, timeout).until(
                EC.visibility_of_element_located((by, value))
            )
            return True
        except Exception:
            return False

    def wait_for(self, name: str, timeout: int = None) -> bool:
        t = timeout or config.explicit_wait
        try:
            by, value = self.loc(name)
            WebDriverWait(self.driver.driver, t).until(
                EC.presence_of_element_located((by, value))
            )
            return True
        except Exception:
            return False

    def scroll_to(self, name: str):
        """Scroll down until element is visible (Android UiScrollable)."""
        by, value = self.loc(name)
        if by == AppiumBy.ACCESSIBILITY_ID:
            self.driver.driver.find_element(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f'new UiScrollable(new UiSelector().scrollable(true)).scrollIntoView('
                f'new UiSelector().description("{value}"))'
            )
        else:
            self.driver.driver.find_element(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f'new UiScrollable(new UiSelector().scrollable(true)).scrollIntoView('
                f'new UiSelector().text("{value}"))'
            )


class HybridBasePage:
    """
    Base page object for hybrid app WebView screens.
    Uses Playwright API once the WebView context is attached.
    Locators are CSS/text/role selectors — AI self-healer-friendly.
    """

    LOCATORS: dict[str, str] = {}   # logical_name → CSS/selector string

    def __init__(self, page: PWPage, driver=None):
        self.page   = page
        self.driver = driver    # MobileDriver — for context switching back to native

    def loc(self, name: str) -> str:
        if name not in self.LOCATORS:
            raise KeyError(f"Locator '{name}' not in {self.__class__.__name__}.LOCATORS")
        return self.LOCATORS[name]

    def find(self, name: str):
        return self.page.locator(self.loc(name))

    def click(self, name: str):
        self.find(name).click()

    def fill(self, name: str, text: str):
        self.find(name).fill(text)

    def text(self, name: str) -> str:
        return self.find(name).inner_text()

    def is_visible(self, name: str) -> bool:
        return self.find(name).is_visible()

    def expect_visible(self, name: str):
        expect(self.find(name)).to_be_visible()

    def expect_text(self, name: str, text: str):
        expect(self.find(name)).to_contain_text(text)

    def switch_to_native(self):
        """Hand control back to Appium native layer."""
        if self.driver:
            self.driver.switch_to_native()
