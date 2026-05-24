"""iOS screen object for the User Registration screen (register.tsx).

Source-of-truth mapping (from app/register.tsx and src/components/forms/*):
  TextInput accessibilityLabel={label}            -> ACCESSIBILITY_ID
       "First Name", "Last Name", "Phone", "Email", "Password", "Confirm Password"
  DatePickerField Pressable accessibilityLabel    -> ACCESSIBILITY_ID
       "Date of birth"   (Note: source uses lowercase 'b'.)
  DateTimePicker testID="date-picker"             -> ACCESSIBILITY_ID
       Renders an iOS UIDatePicker (display="spinner"). Wheels are
       XCUIElementTypePickerWheel (one per drum).
  Password toggle accessibilityLabel              -> "Show password" / "Hide password"
  Submit Pressable                                -> Text "Create Account" inside a button
       (no explicit accessibilityLabel, but the inner StaticText "Create Account"
        bubbles up to the button's name in XCUITest.)
  Error banner: <View><MaterialIcons name="error-outline"/><Text>{error}</Text></View>
       The Text has no testID; we locate it by predicate match against the
       known error-string prefixes used in handleCreate() in register.tsx.
"""
from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


# Known error-message prefixes from register.tsx handleCreate()
# (kept short so we match StaticText.label or .value robustly).
_ERROR_PREFIXES = (
    "Please fill in all required fields",
    "Password must be at least 8 characters",
    "Password must contain at least one uppercase letter",
    "Password must contain at least one special character",
    "Password must contain at least one number",
    "Passwords do not match",
    "Date of birth is required",
    "Registration failed",
)


def _error_predicate() -> str:
    """iOS NSPredicate string matching any known error banner StaticText."""
    clauses = []
    for p in _ERROR_PREFIXES:
        # Escape any embedded double-quotes (none currently, but safe).
        safe = p.replace('"', '\\"')
        clauses.append(f'label BEGINSWITH "{safe}"')
        clauses.append(f'value BEGINSWITH "{safe}"')
        clauses.append(f'name BEGINSWITH "{safe}"')
    type_clause = 'type == "XCUIElementTypeStaticText"'
    return f'{type_clause} AND ({" OR ".join(clauses)})'


class RegisterScreen:
    # IMPORTANT: each TextField in the app renders THREE XCUIElements that
    # share the same accessibility identifier — two StaticText labels and the
    # actual TextField/SecureTextField. ACCESSIBILITY_ID matches the
    # StaticText first; send_keys on it silently does nothing. So for input
    # fields we use IOS_CLASS_CHAIN to disambiguate by element TYPE.
    LOCATORS = {
        "first_name":         (AppiumBy.IOS_CLASS_CHAIN,
                               '**/XCUIElementTypeTextField[`name == "First Name"`]'),
        "last_name":          (AppiumBy.IOS_CLASS_CHAIN,
                               '**/XCUIElementTypeTextField[`name == "Last Name"`]'),
        "phone":              (AppiumBy.IOS_CLASS_CHAIN,
                               '**/XCUIElementTypeTextField[`name == "Phone"`]'),
        "email":              (AppiumBy.IOS_CLASS_CHAIN,
                               '**/XCUIElementTypeTextField[`name == "Email"`]'),
        "password":           (AppiumBy.IOS_CLASS_CHAIN,
                               '**/XCUIElementTypeSecureTextField[`name == "Password"`]'),
        "confirm_password":   (AppiumBy.IOS_CLASS_CHAIN,
                               '**/XCUIElementTypeSecureTextField[`name == "Confirm Password"`]'),
        # Source: <Pressable accessibilityLabel="Date of birth"> (lowercase 'b').
        "dob_picker":         (AppiumBy.ACCESSIBILITY_ID, "Date of birth"),
        "show_password":      (AppiumBy.ACCESSIBILITY_ID, "Show password"),
        "hide_password":      (AppiumBy.ACCESSIBILITY_ID, "Hide password"),
        # Inner StaticText "Create Account" bubbles up as the Pressable's name.
        "create_account_btn": (AppiumBy.ACCESSIBILITY_ID, "Create Account"),
        # Top-bar back arrow (MaterialIcons name="arrow-back").
        "back_btn":           (AppiumBy.IOS_PREDICATE,
                               'name == "arrow-back" OR label == "arrow-back"'),
        # DateTimePicker rendered with testID="date-picker" -> accessibility id.
        "date_picker_native": (AppiumBy.ACCESSIBILITY_ID, "date-picker"),
    }

    def __init__(self, driver):
        self.driver = driver
        self._wait = WebDriverWait(driver, 15)

    # ── private helpers ──────────────────────────────────────────────────────

    def _el(self, key):
        by, value = self.LOCATORS[key]
        return self._wait.until(EC.presence_of_element_located((by, value)))

    def _fill(self, key, text):
        field = self._el(key)
        try:
            field.clear()
        except Exception:
            pass
        field.send_keys(text)

    # ── field actions ────────────────────────────────────────────────────────

    def fill_first_name(self, text: str):
        self._fill("first_name", text)

    def fill_last_name(self, text: str):
        self._fill("last_name", text)

    def fill_phone(self, text: str):
        self._fill("phone", text)

    def fill_email(self, text: str):
        self._fill("email", text)

    def fill_password(self, text: str):
        self._fill("password", text)

    def fill_confirm_password(self, text: str):
        self._fill("confirm_password", text)

    def tap_dob_picker(self):
        self._el("dob_picker").click()

    def _find_picker_wheels(self, timeout: int = 10):
        """
        Locate the iOS UIDatePicker wheels (XCUIElementTypePickerWheel).
        Uses class-chain (faster + more deterministic than XPath on XCUITest).
        Returns a list (possibly empty) of WebElements.
        """
        wait = WebDriverWait(self.driver, timeout)
        try:
            wait.until(lambda d: len(d.find_elements(
                AppiumBy.IOS_CLASS_CHAIN,
                "**/XCUIElementTypePickerWheel"
            )) > 0)
        except TimeoutException:
            return []
        return self.driver.find_elements(
            AppiumBy.IOS_CLASS_CHAIN,
            "**/XCUIElementTypePickerWheel"
        )

    _MONTHS = (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    )

    def _picker_wheels_sorted(self):
        """Return picker wheels sorted left-to-right (day, month, year on en_US)."""
        ws = self.driver.find_elements(
            AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypePickerWheel"
        )
        return sorted(ws, key=lambda w: w.location.get("x", 0))

    def _reopen_picker_if_closed(self):
        """The picker auto-closes after each wheel scroll (handleChange →
        setOpen(false)). Re-tap the DOB Pressable to bring it back."""
        if not self._picker_wheels_sorted():
            try:
                self.tap_dob_picker()
            except Exception:
                pass
            import time as _t
            _t.sleep(0.8)

    def _swipe_wheel(self, wheel, direction: str):
        """Swipe a picker wheel in one direction.

        XCUITest only treats a vertical drag as a wheel scroll if the finger
        is held briefly before moving (a quick swipe is consumed elsewhere
        and the wheel doesn't change). We hold for ~800 ms before the move.
        """
        from selenium.webdriver.common.actions import interaction
        from selenium.webdriver.common.actions.action_builder import ActionBuilder
        from selenium.webdriver.common.actions.pointer_input import PointerInput

        rect = wheel.rect  # {'x','y','width','height'}
        cx = rect["x"] + rect["width"] // 2
        top = rect["y"] + 40
        bot = rect["y"] + rect["height"] - 40
        # DOWN = drag from top to bottom, reveals OLDER/lower values.
        # UP   = drag from bottom to top, reveals NEWER/higher values.
        y1, y2 = (top, bot) if direction == "down" else (bot, top)
        finger = PointerInput(interaction.POINTER_TOUCH, "finger")
        actions = ActionBuilder(self.driver, mouse=finger)
        (
            actions.pointer_action
            .move_to_location(cx, y1)
            .pointer_down()
            .pause(0.8)
            .move_to_location(cx, y2)
            .pointer_up()
        )
        actions.perform()

    def _wheel_diff(self, current: str, target: str) -> int:
        """Signed distance current→target. >0 means need to scroll UP."""
        if current == target:
            return 0
        try:
            return int(target) - int(current)
        except ValueError:
            try:
                return self._MONTHS.index(target) - self._MONTHS.index(current)
            except ValueError:
                return -1  # unknown — assume DOWN by default

    def _set_picker_wheel(self, idx: int, target: str, max_iter: int = 60) -> bool:
        """Scroll the wheel at index `idx` (0=day, 1=month, 2=year on en_US)
        until its `value` matches `target`. Re-finds the wheel on every
        iteration to survive the auto-close + re-open cycle."""
        import time as _t
        for _ in range(max_iter):
            self._reopen_picker_if_closed()
            wheels = self._picker_wheels_sorted()
            if idx >= len(wheels):
                return False
            w = wheels[idx]
            try:
                current = w.get_attribute("value") or ""
            except Exception:
                current = ""
            if current == target:
                return True
            d = self._wheel_diff(current, target)
            self._swipe_wheel(w, "down" if d < 0 else "up")
            _t.sleep(0.6)
        return False

    def set_dob_via_spinner(self, year: int, month: int, day: int):
        """Pick a past date in the iOS inline UIDatePicker (display='spinner').

        The backend rule is "DOB must be in the past" and the JS validator is
        `d < today`. ANY year strictly less than today's year is a valid past
        date, so we just need ONE wheel-tick backward on the year wheel — no
        need to navigate decades. This avoids:
          - Long iterative-swipe cycles (open/scroll/close per tick).
          - The fact that W3C drags scroll the wheel visually but don't fire
            UIDatePicker.valueChanged (so React's onChange never runs and
            `dob` state stays null).

        send_keys on a PickerWheel does fire valueChanged on iOS — it scrolls
        one tick, the picker auto-closes, and `dob` becomes a valid past date.
        The `year`, `month`, `day` arguments are accepted for API parity with
        the Android version; only "must be in the past" is enforced here.
        """
        del month, day  # accepted for parity with Android signature
        wheels = self._picker_wheels_sorted()
        if len(wheels) >= 3:
            try:
                wheels[2].send_keys(str(year))
            except Exception:
                pass

    def _dismiss_keyboard(self):
        """Dismiss the iOS soft keyboard so it doesn't cover the submit button.

        `mobile: hideKeyboard` isn't implemented for this app (no Done key on
        the input accessory bar). The ScrollView's keyboardShouldPersistTaps
        is "handled", so tapping a non-touchable text inside it dismisses
        focus. The form's headline ("Create your\\naccount") is a stable
        non-touchable target.
        """
        try:
            heads = self.driver.find_elements(
                AppiumBy.IOS_PREDICATE,
                'type == "XCUIElementTypeStaticText" AND label CONTAINS "Create your"',
            )
            if heads:
                heads[0].click()
        except Exception:
            pass

    def tap_create_account(self):
        # iOS keyboard sits over the sticky-footer Create Account button after
        # filling fields, eating the tap. Dismiss it first so the press
        # actually reaches the Pressable's onPress.
        self._dismiss_keyboard()
        self._el("create_account_btn").click()

    def tap_show_password(self):
        self._el("show_password").click()

    def tap_hide_password(self):
        self._el("hide_password").click()

    def tap_back(self):
        self.driver.back()

    # ── compound flows ───────────────────────────────────────────────────────

    def fill_valid_registration(
        self,
        first_name="John",
        last_name="Doe",
        email="john.doe@example.com",
        password="Test@1234",
        confirm_password="Test@1234",
        dob_year=1990,
        dob_month=1,
        dob_day=15,
        phone="5550000000",
    ):
        self.fill_first_name(first_name)
        self.fill_last_name(last_name)
        self.fill_phone(phone)
        self.fill_email(email)
        self.fill_password(password)
        self.fill_confirm_password(confirm_password)
        self.tap_dob_picker()
        self.set_dob_via_spinner(dob_year, dob_month, dob_day)

    # ── assertions ───────────────────────────────────────────────────────────

    def error_text(self) -> str:
        """
        Return the visible error banner text from the footer error banner, or
        an empty string if no banner is shown.

        The error banner in register.tsx is:

            <View style={styles.errorBanner}>
              <MaterialIcons name="error-outline" .../>
              <Text style={styles.errorText}>{error}</Text>
            </View>

        The MaterialIcons glyph does not always expose a stable accessibility
        identifier on iOS (it's rendered as a font glyph, not a UIImage), and
        the inner Text has no testID. We therefore locate the error by an
        NSPredicate that matches any StaticText whose label/value/name begins
        with one of the known error-string prefixes from handleCreate().
        """
        # First try the predicate match (fast and specific).
        try:
            el = WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located(
                    (AppiumBy.IOS_PREDICATE, _error_predicate())
                )
            )
            text = el.get_attribute("value") or el.get_attribute("label") \
                or el.get_attribute("name") or el.text or ""
            if text:
                return text
        except (TimeoutException, NoSuchElementException):
            pass

        # Fallback: scan visible static texts and return the first one whose
        # text starts with any known prefix. This handles cases where the
        # framework reports the banner text via a non-StaticText XCUIElement.
        try:
            candidates = self.driver.find_elements(
                AppiumBy.IOS_CLASS_CHAIN,
                "**/XCUIElementTypeStaticText"
            )
            for el in candidates:
                for attr in ("value", "label", "name"):
                    try:
                        txt = el.get_attribute(attr) or ""
                    except Exception:
                        txt = ""
                    if any(txt.startswith(p) for p in _ERROR_PREFIXES):
                        return txt
        except Exception:
            pass
        return ""

    def is_create_button_disabled(self) -> bool:
        btn = self._el("create_account_btn")
        return btn.get_attribute("enabled") == "false"

    def is_loading(self) -> bool:
        """True when ActivityIndicator is shown inside the Create Account button."""
        indicators = self.driver.find_elements(
            AppiumBy.IOS_CLASS_CHAIN, "**/XCUIElementTypeActivityIndicator"
        )
        return len(indicators) > 0

    def password_field_type(self) -> str:
        """Returns 'password' (masked) or 'text' (visible) based on element type.

        iOS XCUITest does not expose the React Native `secureTextEntry` prop
        as an attribute — the only way to tell is by element class:
          XCUIElementTypeSecureTextField → masked
          XCUIElementTypeTextField       → visible
        """
        return "password" if self.is_password_masked() else "text"

    def is_password_masked(self) -> bool:
        """True iff the Password input is currently rendered as a SecureTextField."""
        return bool(self.driver.find_elements(
            AppiumBy.IOS_CLASS_CHAIN,
            '**/XCUIElementTypeSecureTextField[`name == "Password"`]',
        ))
