"""
Appium iOS conftest for the ai-sdlc-patient-portal mobile app.

App info (from app.json + DerivedData):
  Bundle ID : com.anonymous.mobile
  .app path : ~/Library/Developer/Xcode/DerivedData/mobile-.../Debug-iphonesimulator/mobile.app

Override any value via environment variables before running pytest.
"""
import os
from pathlib import Path

import pytest
from appium import webdriver
from appium.options.common.base import AppiumOptions
from selenium.webdriver.support.ui import WebDriverWait

APP_PATH = os.getenv(
    "IOS_APP_PATH",
    os.path.expanduser(
        "~/Library/Developer/Xcode/DerivedData/"
        "mobile-cnwesnvldurcmwbvgglvibqfwmaf/"
        "Build/Products/Debug-iphonesimulator/mobile.app"
    ),
)

APP_SRC_DIR = Path(os.getenv(
    "IOS_APP_SRC_DIR",
    "/Users/sanjay.singh/personal/ai-sdlc-patient-portal/mobile/"
    "ai-sdlc-patient-portal/mobile/app",
))


def _assert_app_is_fresh() -> None:
    """Bail the session if the .app is missing or older than the source.

    Set SKIP_APP_FRESHNESS_CHECK=1 to bypass (e.g. when iterating on tests
    against a known-stable build).
    """
    if os.getenv("SKIP_APP_FRESHNESS_CHECK"):
        return
    app = Path(APP_PATH)
    if not app.exists():
        pytest.exit(
            f"iOS .app not found at {app}.\nRun `make build-ios` to build it.",
            returncode=1,
        )
    if not APP_SRC_DIR.exists():
        return  # source dir not on this machine — nothing to compare against
    try:
        src_mtime = max(
            p.stat().st_mtime
            for p in APP_SRC_DIR.rglob("*.tsx")
        )
    except ValueError:
        return  # no .tsx files found
    app_mtime = app.stat().st_mtime
    if src_mtime > app_mtime:
        pytest.exit(
            f"iOS .app is older than source.\n"
            f"  app:    {app}\n"
            f"  source: {APP_SRC_DIR}\n"
            f"Run `make build-ios` to rebuild, or set SKIP_APP_FRESHNESS_CHECK=1.",
            returncode=1,
        )


@pytest.fixture(scope="session", autouse=True)
def _ensure_fresh_app():
    _assert_app_is_fresh()


def _build_options() -> AppiumOptions:
    caps = {
        "platformName": "iOS",
        "appium:automationName": "XCUITest",
        "appium:bundleId": os.getenv("IOS_BUNDLE_ID", "com.anonymous.mobile"),
        "appium:deviceName": os.getenv("IOS_DEVICE_NAME", "iPhone 16 Pro"),
        "appium:platformVersion": os.getenv("IOS_PLATFORM_VERSION", "18.5"),
        "appium:app": APP_PATH,
        "appium:noReset": False,
        "appium:fullReset": False,
        "appium:simpleIsVisibleCheck": True,
        "appium:keyboardAutocorrection": False,
        "appium:newCommandTimeout": 120,
    }
    opts = AppiumOptions()
    for k, v in caps.items():
        opts.set_capability(k, v)
    return opts


@pytest.fixture(scope="session")
def ios_capabilities():
    return _build_options()


@pytest.fixture(scope="function")
def driver(ios_capabilities):
    appium_url = os.getenv("APPIUM_URL", "http://localhost:4723")
    drv = webdriver.Remote(command_executor=appium_url, options=ios_capabilities)
    drv.implicitly_wait(10)
    yield drv
    drv.quit()


@pytest.fixture(scope="function")
def wait(driver):
    return WebDriverWait(driver, 15)


PLATFORM = "ios"


@pytest.fixture(autouse=True)
def screenshot_on_failure(driver, request):
    yield
    rep_call = getattr(request.node, "rep_call", None)
    rep_setup = getattr(request.node, "rep_setup", None)
    failed_call = rep_call and rep_call.failed
    failed_setup = rep_setup and rep_setup.failed
    if failed_call or failed_setup:
        os.makedirs("reports", exist_ok=True)
        suffix = "_setup" if (failed_setup and not failed_call) else ""
        driver.get_screenshot_as_file(
            f"reports/{PLATFORM}_{request.node.name}{suffix}.png"
        )


def pytest_configure(config):
    # Route pytest-json-report and pytest-html outputs into platform-prefixed files
    # so iOS/Android/Web runs don't overwrite each other's reports.
    if hasattr(config.option, "json_report_file"):
        config.option.json_report_file = f"reports/{PLATFORM}_test_results.json"
    if hasattr(config.option, "htmlpath"):
        config.option.htmlpath = f"reports/{PLATFORM}_test_report.html"

    markers = [
        "ios: iOS native Appium tests",
        "smoke: smoke tests",
        "regression: regression tests",
        "positive: positive / happy-path tests",
        "negative: negative / error tests",
        "edge_case: edge cases and boundary conditions",
        "ui: UI and visual tests",
        "integration: integration tests",
        "high: high priority",
        "medium: medium priority",
        "low: low priority",
        "self_heal: eligible for self-healing locator repair",
    ]
    for m in markers:
        config.addinivalue_line("markers", m)
