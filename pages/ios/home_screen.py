"""iOS screen object for the Home / Dashboard screen.

Best-guess scaffold — locators are educated guesses based on the conventions
used elsewhere in the app (accessibility-label TextFields, "Home"/"Dashboard"/
"Profile" tab labels). If a locator misses at runtime, replace it with the
actual `accessibilityLabel` you see in Appium Inspector.
"""
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class HomeScreen:
    LOCATORS = {
        # Any of these signal that we've landed on the post-login dashboard,
        # which has a bottom tab bar with Home / Appointments / Prescriptions
        # / Profile. First match wins in is_loaded().
        "home_marker":  (AppiumBy.IOS_PREDICATE,
                         'name == "Health Portal" '
                         'OR label BEGINSWITH "Good morning" '
                         'OR label BEGINSWITH "Good afternoon" '
                         'OR label BEGINSWITH "Good evening" '
                         'OR name == "Home" OR name == "Dashboard" '
                         'OR name == "Appointments" OR name == "Prescriptions"'),
        # Bottom tab entry into the user profile screen. The tab is rendered
        # as a Button whose accessibility name is ", Profile" (iOS joins the
        # empty icon label with the visible "Profile" text via ", ").
        "profile_tab":  (AppiumBy.IOS_CLASS_CHAIN,
                         '**/XCUIElementTypeButton[`label ENDSWITH "Profile"`]'),
    }

    def __init__(self, driver):
        self.driver = driver
        self._wait = WebDriverWait(driver, 15)

    def _el(self, key):
        by, value = self.LOCATORS[key]
        return self._wait.until(EC.presence_of_element_located((by, value)))

    def _dismiss_dev_overlays(self):
        """Dismiss RN LogBox / Metro "Open debugger to view warnings" banner.

        The banner sits at the bottom of the screen and obscures the tab bar,
        intercepting taps on Profile / Prescriptions / etc.
        """
        import time

        # Standard "Dismiss" button on red error overlays.
        for _ in range(3):
            btns = self.driver.find_elements(AppiumBy.ACCESSIBILITY_ID, "Dismiss")
            if not btns:
                break
            btns[0].click()
            time.sleep(1)

        # LogBox warning notification — tap its right-edge close target.
        for _ in range(3):
            warns = self.driver.find_elements(
                AppiumBy.IOS_PREDICATE,
                'label BEGINSWITH "!" OR label CONTAINS "Open debugger to view"',
            )
            if not warns:
                break
            rect = warns[0].rect
            cx = rect["x"] + rect["width"] - max(40, rect["width"] // 20)
            cy = rect["y"] + rect["height"] // 2
            try:
                self.driver.execute_script("mobile: tap", {"x": cx, "y": cy})
            except Exception:
                break
            time.sleep(1)

    def is_loaded(self) -> bool:
        """Return True if any home-screen marker element is present.

        Dismisses the LogBox dev banner first since it can sit on top of
        the screen content and warp the accessibility tree.
        """
        self._dismiss_dev_overlays()
        by, value = self.LOCATORS["home_marker"]
        try:
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((by, value))
            )
            return True
        except TimeoutException:
            return False

    def open_user_profile(self):
        """Navigate from home into the User Profile screen.

        Dismisses the RN LogBox dev banner first since it covers the bottom
        tab bar and would otherwise eat the Profile tap.
        """
        self._dismiss_dev_overlays()
        self._el("profile_tab").click()
