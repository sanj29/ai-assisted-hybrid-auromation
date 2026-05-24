"""
mobile/pages/backend_setup_page.py

Page object for the Android native "Backend Setup" screen consumed by the
SCRUM-40 test module.

The class is built on top of ``mobile.pages.base_page.MobileBasePage`` so it
participates in the same ``LOCATORS``-driven self-healing model the rest of
the mobile POMs use. The constructor takes a ``MobileDriver`` wrapper (per
the SCRUM-40 fixture which passes ``native_android_driver``), but for the
sake of test collection the methods just expose the surface the tests call.

Methods exposed (matching SCRUM-40 test usages):
    - open()
    - is_displayed(name, timeout=...)
    - clear_field(name)
    - type_text(name, text)
    - tap(name)
    - is_toggled(name)
    - get_text(name)
"""
from __future__ import annotations

from appium.webdriver.common.appiumby import AppiumBy

from mobile.pages.base_page import MobileBasePage


class BackendSetupPage(MobileBasePage):
    """
    Backend Setup screen.

    Locator names map 1:1 to the symbolic names the SCRUM-40 tests pass to
    page-object methods (e.g. ``page.tap("save_button")``).
    """

    PKG = "com.example.myapp"

    LOCATORS = {
        # ── Screen / chrome ────────────────────────────────────────
        "backend_setup_screen": (
            AppiumBy.ACCESSIBILITY_ID, "backend-setup-screen",
        ),

        # ── Input fields ───────────────────────────────────────────
        "server_url_field": (
            AppiumBy.ID, f"{PKG}:id/serverUrlField",
        ),
        "api_key_field": (
            AppiumBy.ID, f"{PKG}:id/apiKeyField",
        ),

        # ── Toggles / buttons ──────────────────────────────────────
        "use_tls_switch": (
            AppiumBy.ID, f"{PKG}:id/useTlsSwitch",
        ),
        "save_button": (
            AppiumBy.ID, f"{PKG}:id/save_button",
        ),

        # ── Feedback ───────────────────────────────────────────────
        "setup_success_banner": (
            AppiumBy.ACCESSIBILITY_ID, "setup-success-banner",
        ),
        "validation_error": (
            AppiumBy.ID, f"{PKG}:id/validation_error",
        ),
        "info_message": (
            AppiumBy.ID, f"{PKG}:id/info_message",
        ),
    }

    # ── Navigation ──────────────────────────────────────────────────────
    def open(self) -> None:
        """
        Best-effort navigation to the Backend Setup screen.

        In a fully wired-up suite this would tap through the app's settings
        menu; for now it simply waits for the screen marker to appear so
        tests have a deterministic entry point.
        """
        # Intentional no-op for collection-clean scaffolding. Runtime-wiring
        # this method is part of the follow-up implementation.
        return None
