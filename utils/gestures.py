"""
utils/gestures.py
Thin wrappers around Appium 2.x W3C Actions API for common touch gestures.

Exposes both module-level functions and an instance-based ``Gestures`` class
so tests can use whichever style is convenient.

The Appium-Python-Client 3.x removed ``appium.webdriver.common.actions`` —
the W3C action primitives now live in ``selenium.webdriver.common.actions``.
"""
from __future__ import annotations

from typing import Tuple, Union

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.common.actions import interaction
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, WebDriverException


Locator = Tuple[str, str]


def _new_finger(driver) -> ActionBuilder:
    """Build a fresh ActionBuilder backed by a single touch finger."""
    finger = PointerInput(interaction.POINTER_TOUCH, "finger")
    return ActionBuilder(driver, mouse=finger)


def _resolve_element(driver, element_or_locator):
    """
    Accept either a WebElement or a (by, value) tuple and return a WebElement.
    """
    if isinstance(element_or_locator, tuple) and len(element_or_locator) == 2:
        by, value = element_or_locator
        return driver.find_element(by, value)
    return element_or_locator


def tap(driver, element_or_locator, duration_ms: int = 100) -> None:
    """
    Single-finger tap on the centre of a WebElement, or on a (by, value) locator.
    Uses W3C Actions so it works against Appium 2.x.
    """
    element = _resolve_element(driver, element_or_locator)
    rect = element.rect
    x = int(rect["x"] + rect["width"] / 2)
    y = int(rect["y"] + rect["height"] / 2)

    actions = _new_finger(driver)
    actions.pointer_action.move_to_location(x, y)
    actions.pointer_action.pointer_down()
    actions.pointer_action.pause(duration_ms / 1000.0)
    actions.pointer_action.pointer_up()
    actions.perform()


def swipe(
    driver,
    start_x: int = None,
    start_y: int = None,
    end_x: int = None,
    end_y: int = None,
    duration_ms: int = 300,
    direction: str = None,
    percent: float = 0.5,
) -> None:
    """
    Perform a swipe gesture using W3C Actions.

    Two calling conventions are supported:
      * ``swipe(driver, start_x, start_y, end_x, end_y)`` — explicit coords
      * ``swipe(driver, direction="up"|"down"|"left"|"right", percent=0.5)`` —
        compute coords from the current window size

    ``percent`` is the fraction of the screen (along the swipe axis) to traverse.
    """
    if direction is not None:
        size = driver.get_window_size()
        w, h = size["width"], size["height"]
        cx, cy = w // 2, h // 2
        delta_y = int(h * percent / 2)
        delta_x = int(w * percent / 2)
        if direction == "up":
            start_x, start_y, end_x, end_y = cx, cy + delta_y, cx, cy - delta_y
        elif direction == "down":
            start_x, start_y, end_x, end_y = cx, cy - delta_y, cx, cy + delta_y
        elif direction == "left":
            start_x, start_y, end_x, end_y = cx + delta_x, cy, cx - delta_x, cy
        elif direction == "right":
            start_x, start_y, end_x, end_y = cx - delta_x, cy, cx + delta_x, cy
        else:
            raise ValueError(f"Unsupported swipe direction: {direction!r}")

    if None in (start_x, start_y, end_x, end_y):
        raise ValueError(
            "swipe() requires either explicit start/end coordinates "
            "or a 'direction' kwarg."
        )

    actions = _new_finger(driver)
    actions.pointer_action.move_to_location(start_x, start_y)
    actions.pointer_action.pointer_down()
    actions.pointer_action.pause(0.1)
    actions.pointer_action.move_to_location(end_x, end_y)
    actions.pointer_action.pause(duration_ms / 1000.0)
    actions.pointer_action.pointer_up()
    actions.perform()


def scroll_to_element(driver, locator: Locator, max_swipes: int = 5,
                      timeout_per_check: int = 2) -> bool:
    """
    Scroll the screen up (swipe-up gesture) until the locator becomes visible
    or ``max_swipes`` is exhausted. Returns True if the element became visible.

    Tries the Android UiScrollable shortcut first when applicable.
    """
    by, value = locator

    if by == AppiumBy.ACCESSIBILITY_ID:
        selector = (
            'new UiScrollable(new UiSelector().scrollable(true).instance(0))'
            f'.scrollIntoView(new UiSelector().description("{value}"))'
        )
        try:
            driver.find_element(AppiumBy.ANDROID_UIAUTOMATOR, selector)
            return True
        except WebDriverException:
            pass

    for _ in range(max_swipes):
        try:
            WebDriverWait(driver, timeout_per_check).until(
                EC.visibility_of_element_located(locator)
            )
            return True
        except TimeoutException:
            swipe(driver, direction="up", percent=0.5, duration_ms=400)

    try:
        WebDriverWait(driver, timeout_per_check).until(
            EC.visibility_of_element_located(locator)
        )
        return True
    except TimeoutException:
        return False


class Gestures:
    """
    Instance-style wrapper around the module-level gesture functions.
    Useful when a test wants to instantiate ``Gestures(driver)`` once and
    chain multiple calls.
    """

    def __init__(self, driver):
        self.driver = driver

    def tap(self, element_or_locator, duration_ms: int = 100) -> None:
        tap(self.driver, element_or_locator, duration_ms=duration_ms)

    def swipe(self, start_x=None, start_y=None, end_x=None, end_y=None,
              duration_ms: int = 300, direction: str = None,
              percent: float = 0.5) -> None:
        swipe(
            self.driver,
            start_x=start_x, start_y=start_y, end_x=end_x, end_y=end_y,
            duration_ms=duration_ms, direction=direction, percent=percent,
        )

    def scroll_to_element(self, locator: Locator, max_swipes: int = 5) -> bool:
        return scroll_to_element(self.driver, locator, max_swipes=max_swipes)
