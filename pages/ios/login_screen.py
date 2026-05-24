"""iOS screen object for the Sign In screen (login.tsx).

Mirrors the structure of register_screen.py. Same TextField/StaticText
collision applies — each accessibility-labelled TextField renders multiple
XCUIElements with the same identifier, so we disambiguate by element TYPE
via IOS_CLASS_CHAIN for the input fields.
"""
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class LoginScreen:
    LOCATORS = {
        "email":          (AppiumBy.IOS_CLASS_CHAIN,
                           '**/XCUIElementTypeTextField[`name == "Email"`]'),
        "password":       (AppiumBy.IOS_CLASS_CHAIN,
                           '**/XCUIElementTypeSecureTextField[`name == "Password"`]'),
        "show_password":  (AppiumBy.ACCESSIBILITY_ID, "Show password"),
        "hide_password":  (AppiumBy.ACCESSIBILITY_ID, "Hide password"),
        # The "Welcome back" headline StaticText is a stable, non-touchable
        # target inside the ScrollView. Tapping it inside a ScrollView with
        # keyboardShouldPersistTaps="handled" dismisses keyboard focus so the
        # Sign In button is no longer obscured.
        "welcome_text":   (AppiumBy.IOS_PREDICATE,
                           'type == "XCUIElementTypeStaticText" AND name == "Welcome back"'),
        # The login screen has multiple elements named "Sign In" (topbar title
        # StaticText AND the submit Button). Always target the Button explicitly.
        "sign_in_btn":    (AppiumBy.IOS_CLASS_CHAIN,
                           '**/XCUIElementTypeButton[`name == "Sign In"`]'),
        # Fallbacks for environments that label the button differently.
        "login_btn":      (AppiumBy.IOS_CLASS_CHAIN,
                           '**/XCUIElementTypeButton[`name == "Login"`]'),
        "log_in_btn":     (AppiumBy.IOS_CLASS_CHAIN,
                           '**/XCUIElementTypeButton[`name == "Log In"`]'),
        "forgot_password": (AppiumBy.ACCESSIBILITY_ID, "Forgot your password?"),
        "register_link":  (AppiumBy.ACCESSIBILITY_ID, "Register"),
        # On the index/splash screen the app shows "Create Account" and
        # "Sign In" entry buttons. Tap "Sign In" to navigate to the login
        # screen if the app hasn't routed there yet.
        "index_sign_in":  (AppiumBy.IOS_CLASS_CHAIN,
                           '**/XCUIElementTypeButton[`name == "Sign In"`]'),
    }

    def __init__(self, driver):
        self.driver = driver
        self._wait = WebDriverWait(driver, 15)

    # ── private helpers ──────────────────────────────────────────────────────

    def _el(self, key):
        by, value = self.LOCATORS[key]
        return self._wait.until(EC.presence_of_element_located((by, value)))

    def _fill(self, key, text):
        """Robust typing for iOS: focus → clear → mobile:setValue.

        send_keys is known to drop characters on iOS — particularly the first
        keystroke into a freshly-focused SecureTextField, and the first char
        of the second field typed in quick succession. mobile:setValue maps
        to XCUITest's atomic setter and is reliable for both TextField and
        SecureTextField.
        """
        field = self._el(key)
        # Ensure the field has focus so the keyboard is wired up before typing.
        try:
            field.click()
        except Exception:
            pass
        try:
            field.clear()
        except Exception:
            pass
        # This XCUITest driver only supports send_keys (the mobile:replaceValue /
        # setValue script commands raise UnknownMethodException). send_keys is
        # flaky for chars on secondary keyboard layers (_, @, !, $) because
        # iOS can swallow keystrokes during the keyboard-layer switch.
        #
        # Workaround: type char-by-char with a small pause so iOS has time to
        # switch layers. Then verify and retry once if any chars were dropped.
        import time

        def _type_chunked(s: str):
            for ch in s:
                field.send_keys(ch)
                time.sleep(0.08)  # let iOS switch keyboard layers if needed

        _type_chunked(text)

        # Verify and retry once if iOS still dropped something.
        actual = field.get_attribute("value") or ""
        if actual != text:
            try:
                field.clear()
            except Exception:
                pass
            time.sleep(0.2)
            _type_chunked(text)

    # ── navigation ───────────────────────────────────────────────────────────

    def navigate_from_index(self):
        """If the app is on the index/splash screen, tap Sign In to reach login.

        No-op if the Email input is already present (we're already on login).
        """
        by, value = self.LOCATORS["email"]
        if self.driver.find_elements(by, value):
            return  # already on login screen
        index_by, index_value = self.LOCATORS["index_sign_in"]
        btns = self.driver.find_elements(index_by, index_value)
        if btns:
            btns[0].click()

    # ── waits ────────────────────────────────────────────────────────────────

    def wait_for_screen(self, settle_seconds: float = 1.5):
        """Wait for the login screen to mount and its inputs to be stable.

        Auto-navigates from the index/splash screen if needed. The login route
        briefly mounts before its inputs are wired, causing
        StaleElementReferenceException on send_keys if we type immediately.
        """
        self.navigate_from_index()
        self._el("email")
        if settle_seconds:
            import time
            time.sleep(settle_seconds)

    # ── field actions ────────────────────────────────────────────────────────

    def fill_email(self, text: str):
        self._fill("email", text)

    def fill_password(self, text: str):
        self._fill("password", text)

    def tap_show_password(self):
        self._el("show_password").click()

    def tap_hide_password(self):
        self._el("hide_password").click()

    def dismiss_keyboard(self):
        """Dismiss the iOS keyboard so the Sign In button is tappable."""
        try:
            self._el("welcome_text").click()
        except Exception:
            # Fallback: ask Appium to hide the keyboard directly.
            try:
                self.driver.hide_keyboard()
            except Exception:
                pass

    def tap_sign_in(self):
        """Tap the Sign In submit button, with fallbacks for label variants."""
        for key in ("sign_in_btn", "login_btn", "log_in_btn"):
            by, value = self.LOCATORS[key]
            btns = self.driver.find_elements(by, value)
            if btns:
                btns[0].click()
                return
        raise AssertionError("Sign In button not found on login screen")

    # ── convenience flows ────────────────────────────────────────────────────

    def login(self, email: str, password: str):
        """Full flow: wait for the screen, fill credentials, submit."""
        self.wait_for_screen()
        self.fill_email(email)
        self.fill_password(password)
        self.dismiss_keyboard()
        self.tap_sign_in()
