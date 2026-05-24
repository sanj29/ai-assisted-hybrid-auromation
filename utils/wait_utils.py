"""
utils/wait_utils.py
Thin wrappers around Selenium's ``WebDriverWait`` + ``expected_conditions``.

Exposes both module-level functions and a ``WaitUtils`` class, so tests can
use whichever style fits.
"""
from __future__ import annotations

from typing import Iterable, Tuple

from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException


Locator = Tuple[str, str]


def wait_for_element(driver, locator: Locator, timeout: int = 15):
    """
    Wait until a single element is *present* in the DOM/UI tree (not necessarily
    visible) and return it. Raises ``TimeoutException`` if it never appears.
    """
    return WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located(locator)
    )


def wait_for_visibility(driver, locator: Locator, timeout: int = 15):
    """
    Wait until an element is both present and visible, then return it.
    """
    return WebDriverWait(driver, timeout).until(
        EC.visibility_of_element_located(locator)
    )


def wait_for_any(driver, locators: Iterable[Locator], timeout: int = 15):
    """
    Wait until *any* of the supplied locators becomes visible. Returns the
    locator that matched, or raises ``TimeoutException`` if none did.
    """
    deadline_wait = WebDriverWait(driver, timeout)

    def _any_visible(_drv):
        for loc in locators:
            try:
                el = _drv.find_element(*loc)
                if el.is_displayed():
                    return loc
            except Exception:  # noqa: BLE001
                continue
        return False

    return deadline_wait.until(_any_visible)


class WaitUtils:
    """
    Instance- and class-level wrapper around the module-level wait helpers.

    All methods are exposed as both instance methods (when constructed with a
    driver) and ``@staticmethod`` aliases so the class can be used without
    instantiation, e.g. ``WaitUtils.wait_for_any(driver, [...])``.
    """

    def __init__(self, driver):
        self.driver = driver

    def wait_for_element(self, locator: Locator, timeout: int = 15):
        return wait_for_element(self.driver, locator, timeout=timeout)

    def wait_for_visibility(self, locator: Locator, timeout: int = 15):
        return wait_for_visibility(self.driver, locator, timeout=timeout)

    def wait_for_any_instance(self, locators: Iterable[Locator],
                              timeout: int = 15):
        return wait_for_any(self.driver, locators, timeout=timeout)

    # Static aliases — convenient for tests that pass `driver` explicitly.
    wait_for_element_static = staticmethod(wait_for_element)
    wait_for_visibility_static = staticmethod(wait_for_visibility)
    wait_for_any = staticmethod(wait_for_any)
