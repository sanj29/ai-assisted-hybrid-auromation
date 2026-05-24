"""Android screen object for the User Registration screen (register.tsx).

Locator notes (React Native on Android):
- TextInput with accessibilityLabel={label} maps to UIAutomator content-desc.
- AppiumBy.ACCESSIBILITY_ID matches content-desc on Android, same as iOS.
- Resource IDs use the pattern  com.anonymous.mobile:id/<viewId>  but React
  Native views rarely expose stable resource-ids, so we prefer ACCESSIBILITY_ID
  and ANDROID_UIAUTOMATOR as fallbacks.
"""
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class RegisterScreen:
    LOCATORS = {
        "first_name":         (AppiumBy.ACCESSIBILITY_ID, "First Name"),
        "last_name":          (AppiumBy.ACCESSIBILITY_ID, "Last Name"),
        "phone":              (AppiumBy.ACCESSIBILITY_ID, "Phone"),
        "email":              (AppiumBy.ACCESSIBILITY_ID, "Email"),
        "password":           (AppiumBy.ACCESSIBILITY_ID, "Password"),
        "confirm_password":   (AppiumBy.ACCESSIBILITY_ID, "Confirm Password"),
        "dob_picker":         (AppiumBy.ACCESSIBILITY_ID, "Date of birth"),
        "show_password":      (AppiumBy.ACCESSIBILITY_ID, "Show password"),
        "hide_password":      (AppiumBy.ACCESSIBILITY_ID, "Hide password"),
        "create_account_btn": (AppiumBy.ACCESSIBILITY_ID, "Create Account"),
        # Error banner: the error text element follows the error-outline icon
        "error_text": (
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().resourceIdMatches(".*errorText.*")',
        ),
    }

    def __init__(self, driver):
        self.driver = driver
        self._wait = WebDriverWait(driver, 15)

    # ── private helpers ──────────────────────────────────────────────────────

    def _scroll_into_view(self, content_desc: str) -> None:
        # UiAutomator2's accessibility tree only includes laid-out, mostly
        # on-screen views. Fields below the fold or behind the soft keyboard
        # are absent until scrolled in, so do that before any lookup.
        try:
            self.driver.find_element(
                AppiumBy.ANDROID_UIAUTOMATOR,
                'new UiScrollable(new UiSelector().scrollable(true).instance(0))'
                f'.scrollIntoView(new UiSelector().description("{content_desc}"))',
            )
        except Exception:
            pass

    def _el(self, key):
        by, value = self.LOCATORS[key]
        if by == AppiumBy.ACCESSIBILITY_ID:
            self._scroll_into_view(value)
        return self._wait.until(EC.presence_of_element_located((by, value)))

    def _fill(self, key, text):
        field = self._el(key)
        field.clear()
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

    def set_dob_spinner(self, year: int, month: int, day: int):
        """Pick a past date in the Android DatePickerDialog.

        Handles two picker variants:
        - Material calendar (Android 12+, default): tap the year header, pick
          the target year from the year list, navigate months with the
          Previous-month arrow, tap the day cell, then OK.
        - Legacy NumberPicker spinner (older Android): interact with the
          three drums directly.
        """
        import datetime
        import time as _time

        self._wait.until(
            EC.presence_of_element_located(
                (AppiumBy.ANDROID_UIAUTOMATOR,
                 'new UiSelector().className("android.widget.DatePicker")')
            )
        )

        # Spinner mode (legacy)
        drums = self.driver.find_elements(
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().className("android.widget.NumberPicker")',
        )
        if len(drums) >= 3:
            target = datetime.date(year, month, day)
            drums[0].send_keys(target.strftime("%B"))
            drums[1].send_keys(str(day))
            drums[2].send_keys(str(year))
            self._tap_picker_ok()
            return

        # Calendar mode (Material 3): year → month → day
        today = datetime.date.today()
        target_month_name = datetime.date(year, month, 1).strftime("%B")

        # 1. Change year via year-picker if different from today's year.
        # The Material year list opens anchored on the current year (e.g.
        # showing 2020–2026 with 2026 selected). Past years sit ABOVE this
        # window, so we must scroll BACKWARD (UiScrollable's forward-only
        # scrollIntoView won't reach them).
        if year != today.year:
            year_headers = self.driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f'new UiSelector().text("{today.year}")',
            )
            if year_headers:
                year_headers[0].click()
                _time.sleep(0.8)
                target_year = str(year)
                for _ in range(60):
                    if self.driver.find_elements(
                        AppiumBy.ANDROID_UIAUTOMATOR,
                        f'new UiSelector().text("{target_year}")',
                    ):
                        break
                    try:
                        self.driver.find_element(
                            AppiumBy.ANDROID_UIAUTOMATOR,
                            'new UiScrollable(new UiSelector().scrollable(true)'
                            '.instance(0)).scrollBackward()',
                        )
                    except Exception:
                        break
                year_els = self.driver.find_elements(
                    AppiumBy.ANDROID_UIAUTOMATOR,
                    f'new UiSelector().text("{target_year}")',
                )
                if year_els:
                    year_els[0].click()
                    _time.sleep(0.5)

        # 2. Navigate to target month using the Previous-month arrow.
        # After year selection the picker stays on today's month within the
        # target year, so for any year < today we always go BACKWARDS in time.
        for _ in range(18):
            if self.driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f'new UiSelector().descriptionContains("{target_month_name} {year}")',
            ):
                break
            prev = self.driver.find_elements(
                AppiumBy.ACCESSIBILITY_ID, "Previous month",
            )
            if not prev:
                break
            prev[0].click()
            _time.sleep(0.3)

        # 3. Tap the target day cell by its content-desc ("DD Month YYYY")
        target_desc = f"{day:02d} {target_month_name} {year}"
        day_els = self.driver.find_elements(
            AppiumBy.ANDROID_UIAUTOMATOR,
            f'new UiSelector().description("{target_desc}")',
        )
        if day_els:
            day_els[0].click()
            _time.sleep(0.3)

        # 4. Confirm
        self._tap_picker_ok()

    def _tap_picker_ok(self):
        for label in ("OK", "Done", "Set"):
            els = self.driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                f'new UiSelector().text("{label}")',
            )
            if els:
                els[0].click()
                return

    def tap_create_account(self):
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
        self.set_dob_spinner(dob_year, dob_month, dob_day)

    # ── assertions ───────────────────────────────────────────────────────────

    def error_text(self) -> str:
        """Return visible error banner text, or empty string if none shown."""
        # The error banner in register.tsx renders errorText next to error-outline icon.
        # On Android we match by content-desc pattern or fall back to XPath text search.
        strategies = [
            # Try resource-id pattern first (may not exist in RN)
            (AppiumBy.ANDROID_UIAUTOMATOR,
             'new UiSelector().resourceIdMatches(".*errorText.*")'),
            # Fall back: any text element sibling of an image named "error-outline"
            (AppiumBy.XPATH,
             '//*[@content-desc="error-outline"]/following-sibling::'
             'android.widget.TextView'),
            # Last resort: match any element whose text starts with a known
            # error prefix. starts-with (not contains) so the bare "Password"
            # field label doesn't match — only "Password must…" errors do.
            # `*` (not android.widget.TextView) because RN renders Text as
            # ReactTextView/AppCompatTextView depending on arch and version.
            (AppiumBy.XPATH,
             '//*['
             'starts-with(@text,"Please ") '
             'or starts-with(@text,"Password must") '
             'or starts-with(@text,"Passwords do") '
             'or starts-with(@text,"Date of birth") '
             'or starts-with(@text,"Registration failed")]'),
        ]
        for by, value in strategies:
            try:
                el = WebDriverWait(self.driver, 3).until(
                    EC.presence_of_element_located((by, value))
                )
                text = el.text or el.get_attribute("text") or ""
                if text.strip():
                    return text.strip()
            except Exception:
                continue
        return ""

    def is_create_button_disabled(self) -> bool:
        btn = self._el("create_account_btn")
        return btn.get_attribute("enabled") == "false"

    def is_loading(self) -> bool:
        indicators = self.driver.find_elements(
            AppiumBy.ANDROID_UIAUTOMATOR,
            'new UiSelector().className("android.widget.ProgressBar")',
        )
        return len(indicators) > 0

    def password_is_masked(self) -> bool:
        """True when the password field is in secure (masked) mode."""
        field = self._el("password")
        # password attribute is None/empty when masked, contains text when visible
        pwd_attr = field.get_attribute("password")
        return pwd_attr in (None, "", "true", "true")
