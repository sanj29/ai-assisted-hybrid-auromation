"""
Shared configuration for the QA Automation Framework.
Supports Web (Playwright), Native Mobile (Appium), and Hybrid (Appium + Playwright).

All secrets MUST be set as environment variables or in a local .env file.
Never hardcode credentials here — add .env to .gitignore.
"""
import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


def _int_env(key: str, default: int) -> int:
    """Safely parse an integer env var; falls back to default if unset or invalid."""
    val = os.getenv(key, "").strip()
    if not val:
        return default
    try:
        return int(val)
    except ValueError:
        raise ValueError(
            f"Environment variable {key}='{val}' is not a valid integer. "
            f"Expected a number (e.g. {default})."
        )


@dataclass
class Config:
    # ── Anthropic ──────────────────────────────────────────────────────────────
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    claude_model: str      = "claude-sonnet-4-20250514"

    # ── Jira ───────────────────────────────────────────────────────────────────
    jira_url: str         = field(default_factory=lambda: os.getenv("JIRA_URL", "https://intelera-team-gbifcm47.atlassian.net").rstrip("/"))
    jira_email: str       = field(default_factory=lambda: os.getenv("JIRA_EMAIL", "sanjay.singh@intelera.tech"))
    jira_api_token: str   = field(default_factory=lambda: os.getenv("JIRA_TOKEN", ""))   # set in .env
    jira_project_key: str = field(default_factory=lambda: os.getenv("JIRA_PROJECT_KEY", "SCRUM"))

    # ── Paths ──────────────────────────────────────────────────────────────────
    test_cases_dir:     str = "test_cases"
    scripts_dir:        str = "scripts"
    reports_dir:        str = "reports"
    healed_locators_db: str = "healed_locators.json"

    # ── Web (Playwright) ───────────────────────────────────────────────────────
    base_url: str = field(default_factory=lambda: os.getenv("BASE_URL", "http://localhost:3000"))

    # ── Appium Server ──────────────────────────────────────────────────────────
    appium_host: str = field(default_factory=lambda: os.getenv("APPIUM_HOST", "127.0.0.1"))
    appium_port: int = field(default_factory=lambda: _int_env("APPIUM_PORT", 4723))

    # ── Android ────────────────────────────────────────────────────────────────
    android_device_name:      str = field(default_factory=lambda: os.getenv("ANDROID_DEVICE_NAME", "emulator-5554"))
    android_platform_version: str = field(default_factory=lambda: os.getenv("ANDROID_PLATFORM_VERSION", "13.0"))
    android_app_path:         str = field(default_factory=lambda: os.getenv("ANDROID_APP_PATH", ""))       # path to .apk
    android_app_package:      str = field(default_factory=lambda: os.getenv("ANDROID_APP_PACKAGE", ""))    # e.g. com.example.app
    android_app_activity:     str = field(default_factory=lambda: os.getenv("ANDROID_APP_ACTIVITY", ""))   # e.g. .MainActivity
    # Only needed for hybrid apps — identifies the WebView context in Appium
    android_webview_app_id:   str = field(default_factory=lambda: os.getenv("ANDROID_APP_ID", ""))

    # ── iOS ────────────────────────────────────────────────────────────────────
    ios_device_name:      str = field(default_factory=lambda: os.getenv("IOS_DEVICE_NAME", "iPhone 15"))
    ios_platform_version: str = field(default_factory=lambda: os.getenv("IOS_PLATFORM_VERSION", "17.0"))
    ios_app_path:         str = field(default_factory=lambda: os.getenv("IOS_APP_PATH", ""))          # path to .ipa / .app
    ios_bundle_id:        str = field(default_factory=lambda: os.getenv("IOS_BUNDLE_ID", ""))         # e.g. com.example.app
    ios_udid:             str = field(default_factory=lambda: os.getenv("IOS_UDID", ""))              # real device UDID; empty = simulator
    ios_wda_local_port:   int = field(default_factory=lambda: _int_env("IOS_WDA_LOCAL_PORT", 8100))

    # ── Hybrid WebView ─────────────────────────────────────────────────────────
    # Context name prefix Appium uses to identify the WebView (e.g. "WEBVIEW_com.example.app")
    webview_context_prefix: str = field(default_factory=lambda: os.getenv("WEBVIEW_CONTEXT", "WEBVIEW"))
    # CDP endpoint for Playwright to attach to the WebView (required for hybrid mode)
    playwright_cdp_url:     str = field(default_factory=lambda: os.getenv("PLAYWRIGHT_CDP_URL", ""))

    # ── Test Behaviour ─────────────────────────────────────────────────────────
    implicit_wait:         int  = field(default_factory=lambda: _int_env("IMPLICIT_WAIT", 10))
    explicit_wait:         int  = field(default_factory=lambda: _int_env("EXPLICIT_WAIT", 30))
    screenshot_on_failure: bool = True
    video_on_failure:      bool = field(default_factory=lambda: os.getenv("RECORD_VIDEO", "").lower() == "true")

    # ── Computed properties ────────────────────────────────────────────────────

    @property
    def appium_url(self) -> str:
        return f"http://{self.appium_host}:{self.appium_port}"

    @property
    def appium_command_executor(self) -> str:
        return f"http://{self.appium_host}:{self.appium_port}/wd/hub"

    # ── Appium capabilities builders ───────────────────────────────────────────

    def android_capabilities(self, app_type: str = "native") -> dict:
        """
        Build Appium desired capabilities for Android.

        app_type: "native" | "hybrid"

        Usage:
            driver = webdriver.Remote(
                command_executor=config.appium_command_executor,
                desired_capabilities=config.android_capabilities(),
            )
        """
        if self.android_app_path:
            app_config = {"app": self.android_app_path}
        elif self.android_app_package and self.android_app_activity:
            app_config = {
                "appPackage":  self.android_app_package,
                "appActivity": self.android_app_activity,
            }
        else:
            raise ValueError(
                "Android config incomplete. Set either:\n"
                "  ANDROID_APP_PATH  — path to .apk to install, or\n"
                "  ANDROID_APP_PACKAGE + ANDROID_APP_ACTIVITY — to launch an already-installed app"
            )

        caps = {
            "platformName":      "Android",
            "deviceName":        self.android_device_name,
            "platformVersion":   self.android_platform_version,
            "automationName":    "UiAutomator2",
            "newCommandTimeout": self.explicit_wait,
            "noReset":           False,
            **app_config,
        }

        if app_type == "hybrid":
            if not self.android_webview_app_id:
                raise ValueError(
                    "Hybrid WebView mode requires ANDROID_APP_ID "
                    "(the app package name used to identify the WebView context, "
                    "e.g. com.example.app → context will be WEBVIEW_com.example.app)"
                )
            caps.update({
                "chromedriverExecutableDir": "/usr/local/bin",  # adjust to your chromedriver path
                "ensureWebviewsHavePages":   True,
                "nativeWebScreenshot":       True,
            })

        return caps

    def ios_capabilities(self, app_type: str = "native") -> dict:
        """
        Build Appium desired capabilities for iOS.

        app_type: "native" | "hybrid"

        Usage:
            driver = webdriver.Remote(
                command_executor=config.appium_command_executor,
                desired_capabilities=config.ios_capabilities(),
            )
        """
        if not self.ios_app_path and not self.ios_bundle_id:
            raise ValueError(
                "iOS config incomplete. Set either:\n"
                "  IOS_APP_PATH   — path to .ipa or .app to install, or\n"
                "  IOS_BUNDLE_ID  — bundle ID to launch an already-installed app"
            )

        caps = {
            "platformName":      "iOS",
            "deviceName":        self.ios_device_name,
            "platformVersion":   self.ios_platform_version,
            "automationName":    "XCUITest",
            "wdaLocalPort":      self.ios_wda_local_port,
            "newCommandTimeout": self.explicit_wait,
            "noReset":           False,
        }

        if self.ios_app_path:
            caps["app"] = self.ios_app_path
        if self.ios_bundle_id:
            caps["bundleId"] = self.ios_bundle_id
        # Only set udid for real devices; omit entirely for simulators
        if self.ios_udid:
            caps["udid"] = self.ios_udid

        if app_type == "hybrid":
            if not self.playwright_cdp_url:
                raise ValueError(
                    "Hybrid WebView mode requires PLAYWRIGHT_CDP_URL "
                    "(the CDP endpoint Playwright connects to via iOS WebKit Debug Proxy)"
                )
            caps["startIWDP"] = True  # start iOS WebKit Debug Proxy automatically

        return caps

    # ── Validation ─────────────────────────────────────────────────────────────

    def validate(self, mode: str = "web") -> None:
        """
        Call at startup to catch missing required config early.

        mode: "web" | "android" | "ios" | "hybrid-android" | "hybrid-ios"

        Usage:
            config.validate(mode="android")   # raises EnvironmentError if anything is missing
        """
        errors = []

        if not self.jira_api_token:
            errors.append("JIRA_TOKEN is not set — required to fetch Jira stories")

        if mode in ("android", "hybrid-android"):
            if not self.android_app_path and not (self.android_app_package and self.android_app_activity):
                errors.append(
                    "Android mode requires ANDROID_APP_PATH, "
                    "or both ANDROID_APP_PACKAGE + ANDROID_APP_ACTIVITY"
                )
            if mode == "hybrid-android" and not self.android_webview_app_id:
                errors.append("Hybrid Android mode requires ANDROID_APP_ID")

        if mode in ("ios", "hybrid-ios"):
            if not self.ios_app_path and not self.ios_bundle_id:
                errors.append("iOS mode requires IOS_APP_PATH or IOS_BUNDLE_ID")
            if mode == "hybrid-ios" and not self.playwright_cdp_url:
                errors.append("Hybrid iOS mode requires PLAYWRIGHT_CDP_URL")

        if errors:
            bullet = "\n".join(f"  ✗ {e}" for e in errors)
            raise EnvironmentError(
                f"\nMissing required configuration for mode='{mode}':\n{bullet}\n\n"
                "Set values in your .env file or export them before running.\n"
                "Jira API token: https://id.atlassian.com/manage-profile/security/api-tokens"
            )


# ── Singleton ──────────────────────────────────────────────────────────────────
config = Config()