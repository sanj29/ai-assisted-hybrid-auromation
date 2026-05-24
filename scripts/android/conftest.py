import os
from pathlib import Path

import pytest
from appium import webdriver
from appium.options.android import UiAutomator2Options
from selenium.webdriver.support.ui import WebDriverWait

PLATFORM = "android"

APPIUM_URL = os.getenv("APPIUM_URL", "http://localhost:4723")
REPORTS_DIR = Path("reports")

# Where the React Native source lives — used for the freshness check.
APP_SRC_DIR = Path(os.getenv(
    "ANDROID_APP_SRC_DIR",
    "/Users/sanjay.singh/personal/ai-sdlc-patient-portal/mobile/"
    "ai-sdlc-patient-portal/mobile/app",
))

# Default APK path produced by `make build-android` (./gradlew assembleDebug).
DEFAULT_APK_PATH = (
    "/Users/sanjay.singh/personal/ai-sdlc-patient-portal/mobile/"
    "ai-sdlc-patient-portal/mobile/android/app/build/outputs/apk/debug/app-debug.apk"
)


def _assert_app_is_fresh() -> None:
    """Bail the session if the APK is missing or older than the source.

    Set SKIP_APP_FRESHNESS_CHECK=1 to bypass.
    """
    if os.getenv("SKIP_APP_FRESHNESS_CHECK"):
        return
    apk_path = Path(os.getenv("ANDROID_APP_PATH") or DEFAULT_APK_PATH)
    if not apk_path.exists():
        pytest.exit(
            f"Android APK not found at {apk_path}.\n"
            "Run `make build-android` to build it.",
            returncode=1,
        )
    if not APP_SRC_DIR.exists():
        return
    try:
        src_mtime = max(p.stat().st_mtime for p in APP_SRC_DIR.rglob("*.tsx"))
    except ValueError:
        return
    apk_mtime = apk_path.stat().st_mtime
    if src_mtime > apk_mtime:
        pytest.exit(
            f"Android APK is older than source.\n"
            f"  apk:    {apk_path}\n"
            f"  source: {APP_SRC_DIR}\n"
            f"Run `make build-android` to rebuild, or set SKIP_APP_FRESHNESS_CHECK=1.",
            returncode=1,
        )


@pytest.fixture(scope="session", autouse=True)
def _ensure_fresh_app():
    _assert_app_is_fresh()


def pytest_configure(config):
    # Route pytest-json-report and pytest-html outputs into platform-prefixed files
    # so iOS/Android/Web runs don't overwrite each other's reports.
    if hasattr(config.option, "json_report_file"):
        config.option.json_report_file = f"reports/{PLATFORM}_test_results.json"
    if hasattr(config.option, "htmlpath"):
        config.option.htmlpath = f"reports/{PLATFORM}_test_report.html"

    config.addinivalue_line("markers", "android: tests that run on Android")
    config.addinivalue_line("markers", "smoke: smoke test suite")
    config.addinivalue_line("markers", "regression: regression test suite")
    config.addinivalue_line("markers", "positive: positive/happy-path scenarios")
    config.addinivalue_line("markers", "negative: negative/error-path scenarios")
    config.addinivalue_line("markers", "edge_case: boundary and edge-case scenarios")
    config.addinivalue_line("markers", "ui: UI-level tests")
    config.addinivalue_line("markers", "integration: integration tests")
    config.addinivalue_line("markers", "high: high priority")
    config.addinivalue_line("markers", "medium: medium priority")
    config.addinivalue_line("markers", "low: low priority")
    config.addinivalue_line("markers", "self_heal: tests using self-healing locators")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(scope="session")
def android_capabilities():
    caps = {
        "platformName": "Android",
        "automationName": "UiAutomator2",
        "deviceName": os.getenv("ANDROID_DEVICE_NAME", "emulator-5554"),
        "platformVersion": os.getenv("ANDROID_PLATFORM_VERSION", "16"),
        "appPackage": os.getenv("ANDROID_APP_PACKAGE", "com.anonymous.mobile"),
        "appActivity": os.getenv("ANDROID_APP_ACTIVITY", ".MainActivity"),
        "newCommandTimeout": 300,
        "autoGrantPermissions": True,
        "noReset": False,
        "fullReset": False,
    }

    app_path = os.getenv("ANDROID_APP_PATH")
    if app_path:
        caps["app"] = app_path

    return UiAutomator2Options().load_capabilities(caps)


@pytest.fixture(scope="function")
def driver(android_capabilities):
    drv = webdriver.Remote(command_executor=APPIUM_URL, options=android_capabilities)
    drv.implicitly_wait(0)
    yield drv
    try:
        drv.quit()
    except Exception:
        pass


@pytest.fixture(scope="function")
def wait(driver):
    return WebDriverWait(driver, 15)


@pytest.fixture(autouse=True)
def screenshot_on_failure(request):
    yield
    rep_call = getattr(request.node, "rep_call", None)
    rep_setup = getattr(request.node, "rep_setup", None)
    failed = (rep_call and rep_call.failed) or (rep_setup and rep_setup.failed)
    if not failed:
        return

    drv = request.node.funcargs.get("driver")
    if drv is None:
        return

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = request.node.name.replace("/", "_").replace("::", "_")
    path = REPORTS_DIR / f"{PLATFORM}_{safe_name}.png"
    try:
        drv.get_screenshot_as_file(str(path))
    except Exception:
        pass