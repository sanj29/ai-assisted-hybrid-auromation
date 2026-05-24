#!/usr/bin/env python3
"""
Task 2: AI-Powered Test Script Generator
Reads CSV test cases and generates Python test scripts using Claude AI.

Supports:
  - Web (Playwright/pytest-playwright) — default
  - iOS native (Appium + pytest) — use --platform ios

Usage:
    python script_generator.py --input test_cases/test_cases.csv
    python script_generator.py --input test_cases/test_cases.csv --platform ios
    python script_generator.py --input test_cases/test_cases.csv --filter-story PROJ-101
    python script_generator.py --input test_cases/test_cases.csv --filter-tag smoke
"""

import argparse
import ast
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config


def _run_claude(prompt: str) -> str:
    """Run a prompt through the local Claude Code CLI and return the output."""
    result = subprocess.run(
        ["claude", "-p", prompt, "--output-format", "text"],
        capture_output=True, text=True, timeout=360
    )
    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        stdout = (result.stdout or "").strip()
        details = stderr or stdout or "(no output on stdout or stderr)"
        raise RuntimeError(
            f"claude CLI exited {result.returncode}: {details[:800]}"
        )
    return result.stdout.strip()

try:
    from rich.console import Console
    from rich.syntax import Syntax
    from rich.progress import Progress, SpinnerColumn, TextColumn
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


# ─────────────────────────────────────────────
# Test Case Reader
# ─────────────────────────────────────────────

def read_test_cases(csv_path: str, filter_story: str = None, filter_tag: str = None) -> list[dict]:
    """Read and optionally filter test cases from CSV."""
    test_cases = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if filter_story and row.get("jira_story") != filter_story:
                continue
            if filter_tag and filter_tag not in row.get("tags", ""):
                continue
            test_cases.append(row)
    return test_cases


def group_by_story(test_cases: list[dict]) -> dict[str, list[dict]]:
    """Group test cases by Jira story key."""
    groups = {}
    for tc in test_cases:
        story = tc.get("jira_story", "UNKNOWN")
        groups.setdefault(story, []).append(tc)
    return groups


# ─────────────────────────────────────────────
# iOS Native (Appium) Script Generator
# ─────────────────────────────────────────────

IOS_FRAMEWORK_CONTEXT = """
The project uses Appium 2.x with Python (pytest + Appium-Python-Client) for iOS native testing.
Framework structure:
- conftest.py: fixtures (driver, app capabilities)
- pages/: Page Object Model classes using MobileBy locators
- tests/: test files named test_ios_<story>.py
- utils/: helpers (gestures, wait_utils, data_factory)

Appium server: APPIUM_URL env (default: http://localhost:4723)
App capabilities come from env:
  - IOS_BUNDLE_ID (e.g. com.example.myapp)
  - IOS_DEVICE_NAME (e.g. iPhone 15 Pro)
  - IOS_PLATFORM_VERSION (e.g. 17.0)
  - IOS_APP_PATH (absolute path to .app or .ipa, or use bundleId for installed apps)

Locator strategy preference (in order):
1. Accessibility ID: driver.find_element(AppiumBy.ACCESSIBILITY_ID, "submitButton")
2. XCUITest predicate: driver.find_element(AppiumBy.IOS_PREDICATE, 'name == "Submit"')
3. XCUITest class chain: driver.find_element(AppiumBy.IOS_CLASS_CHAIN, '**/XCUIElementTypeButton[`label == "Submit"`]')
4. XPath (last resort): driver.find_element(AppiumBy.XPATH, '//XCUIElementTypeButton[@name="Submit"]')

Use WebDriverWait + expected_conditions for waits.
Use driver.get_screenshot_as_file(path) on failure.
"""

IOS_SCRIPT_TEMPLATE_PROMPT = """
You are a senior QA automation engineer expert in Appium 2.x with Python for iOS native apps.

{framework_context}

Generate a complete pytest test file for the following test cases from Jira story: {story_key}

Story Summary: {story_summary}

TEST CASES:
{test_cases_json}

Requirements:
1. Import pytest, AppiumBy, webdriver from appium, WebDriverWait, expected_conditions
2. Use Page Object Model — reference page objects (don't implement them here)
3. Each test case becomes one test function: test_<snake_case_story_summary>_<test_id>_<snake_case_title>
4. Add @pytest.mark.<type> and @pytest.mark.<priority> markers
5. Include detailed step comments matching test_steps
6. Implement assertions for expected_result using assert statements
7. Add screenshot on failure via pytest fixture
8. Use WebDriverWait (not time.sleep) for any waits
9. Add docstrings with test_id, jira_story, and expected_result
10. Add @pytest.mark.self_heal for locator issues
11. Include module-level docstring explaining the story being tested
12. Handle device-specific gestures (tap, swipe, scroll) using Appium TouchAction or W3C Actions

Generate ONLY the Python code. No markdown, no explanation.
"""

IOS_CONFTEST_MOCK = '''import os
import pytest
from appium import webdriver
from appium.options import XCUITestOptions
from selenium.webdriver.support.ui import WebDriverWait


@pytest.fixture(scope="session")
def ios_capabilities():
    options = XCUITestOptions()
    options.bundle_id = os.getenv("IOS_BUNDLE_ID", "com.example.myapp")
    options.device_name = os.getenv("IOS_DEVICE_NAME", "iPhone 15 Pro")
    options.platform_version = os.getenv("IOS_PLATFORM_VERSION", "17.0")
    app_path = os.getenv("IOS_APP_PATH")
    if app_path:
        options.app = app_path
    options.automation_name = "XCUITest"
    options.no_reset = False
    return options


@pytest.fixture(scope="function")
def driver(ios_capabilities):
    appium_url = os.getenv("APPIUM_URL", "http://localhost:4723")
    drv = webdriver.Remote(appium_url, options=ios_capabilities)
    drv.implicitly_wait(10)
    yield drv
    drv.quit()


@pytest.fixture(scope="function")
def wait(driver):
    return WebDriverWait(driver, 15)


@pytest.fixture(autouse=True)
def screenshot_on_failure(driver, request):
    yield
    if request.node.rep_call.failed:
        path = f"reports/{request.node.name}.png"
        driver.get_screenshot_as_file(path)


def pytest_configure(config):
    for m in ["smoke", "regression", "positive", "negative", "edge_case",
              "ui", "integration", "high", "medium", "low", "self_heal", "ios"]:
        config.addinivalue_line("markers", m)
'''


def _mock_ios_script(story_key: str, test_cases: list[dict]) -> str:
    lines = [
        f'"""iOS native tests for {story_key}: {test_cases[0].get("story_summary", "")}"""',
        "import pytest",
        "from appium.webdriver.common.appiumby import AppiumBy",
        "from selenium.webdriver.support import expected_conditions as EC",
        "",
    ]
    for tc in test_cases:
        tid = tc.get("test_id", "TC_000")
        title = tc.get("test_title", "test")
        summary_slug = tc.get("story_summary", story_key).lower().replace(" ", "_").replace("-", "_").replace(":", "")
        fn = f"test_{summary_slug}_{tid.lower().replace('-', '_')}_{title[:30].lower().replace(' ', '_').replace(':', '')}"
        tc_type = tc.get("test_type", "Positive").lower().replace(" ", "_")
        priority = tc.get("priority", "medium").lower()
        steps = tc.get("test_steps", "").split(" | ")
        lines += [
            f"@pytest.mark.ios",
            f"@pytest.mark.{tc_type}",
            f"@pytest.mark.{priority}",
            f"def {fn}(driver, wait):",
            f'    """{tid}: {tc.get("expected_result", "")}"""',
        ]
        for step in steps:
            lines.append(f"    # {step.strip()}")
        lines += [
            "    # TODO: implement Appium locators",
            "    assert True  # placeholder",
            "",
        ]
    return "\n".join(lines)


class AppiumiOSScriptGenerator:
    def __init__(self, mock: bool = False):
        self.mock = mock

    def generate_script(self, story_key: str, test_cases: list[dict],
                        page_objects_source: str = "") -> str:
        # page_objects_source accepted for signature parity with the web
        # generator; iOS prompt does not currently consume it.
        del page_objects_source
        if self.mock:
            return _mock_ios_script(story_key, test_cases)
        story_summary = test_cases[0].get("story_summary", "") if test_cases else ""
        cases_for_prompt = [
            {
                "test_id": tc.get("test_id"),
                "test_title": tc.get("test_title"),
                "test_type": tc.get("test_type"),
                "priority": tc.get("priority"),
                "preconditions": tc.get("preconditions"),
                "test_steps": tc.get("test_steps", "").split(" | "),
                "expected_result": tc.get("expected_result"),
                "test_data": tc.get("test_data"),
                "tags": tc.get("tags", "").split(", "),
                "automation_complexity": tc.get("automation_complexity"),
            }
            for tc in test_cases
        ]
        prompt = IOS_SCRIPT_TEMPLATE_PROMPT.format(
            framework_context=IOS_FRAMEWORK_CONTEXT,
            story_key=story_key,
            story_summary=story_summary,
            test_cases_json=json.dumps(cases_for_prompt, indent=2),
        )
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        return script

    def generate_conftest(self, stories: list[str]) -> str:
        if self.mock:
            return IOS_CONFTEST_MOCK
        prompt = f"""
Generate a complete pytest conftest.py for an Appium iOS native test suite.

{IOS_FRAMEWORK_CONTEXT}

Stories covered: {', '.join(stories)}

Include:
1. ios_capabilities fixture (XCUITestOptions from env vars)
2. driver fixture (scope=function, Remote webdriver, quits after test)
3. wait fixture (WebDriverWait 15s)
4. screenshot_on_failure fixture (autouse, saves PNG to reports/)
5. Markers registration in pytest_configure (ios, smoke, regression, positive,
   negative, edge_case, ui, integration, high, medium, low, self_heal)

Generate ONLY Python code. No markdown.
"""
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script

    def generate_page_objects(self, story_key: str, test_cases: list[dict]) -> str:
        if self.mock:
            cls = story_key.replace("-", "").title() + "Screen"
            return (
                f'"""iOS page objects for {story_key} (mock)."""\n'
                f"from appium.webdriver.common.appiumby import AppiumBy\n\n"
                f"class {cls}:\n"
                f'    LOCATORS = {{"submit": (AppiumBy.ACCESSIBILITY_ID, "submitButton")}}\n'
                f"    def __init__(self, driver):\n        self.driver = driver\n"
            )
        hints = " ".join(tc.get("playwright_hints", "") for tc in test_cases)
        prompt = f"""
Generate Appium iOS Page Object Model classes for story {story_key}.

{IOS_FRAMEWORK_CONTEXT}

Context/hints from test cases:
{hints}

Create a pages/{story_key.lower().replace('-', '_')}_ios_screens.py file with:
1. One class per major screen/component tested, named <Screen>Screen
2. __init__(self, driver) constructor
3. Locator properties as tuples: (AppiumBy.ACCESSIBILITY_ID, "id")
4. Action methods (tap_submit, fill_username, swipe_up, etc.)
5. Wait methods using WebDriverWait
6. LOCATORS dict at class level (for self-healer to patch)

Generate ONLY Python code. No markdown.
"""
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script


# ─────────────────────────────────────────────
# Android Native (Appium) Script Generator
# ─────────────────────────────────────────────

ANDROID_FRAMEWORK_CONTEXT = """
The project uses Appium 2.x with Python (pytest + Appium-Python-Client) for Android native testing.
Framework structure:
- conftest.py: fixtures (driver, app capabilities)
- pages/: Page Object Model classes using AppiumBy locators
- tests/: test files named test_android_<story>.py
- utils/: helpers (gestures, wait_utils, data_factory)

Appium server: APPIUM_URL env (default: http://localhost:4723)
App capabilities come from env:
  - ANDROID_APP_PACKAGE (e.g. com.example.myapp)
  - ANDROID_APP_ACTIVITY (e.g. com.example.myapp.MainActivity)
  - ANDROID_DEVICE_NAME (e.g. emulator-5554)
  - ANDROID_PLATFORM_VERSION (e.g. 13)
  - ANDROID_APP_PATH (absolute path to .apk, or omit if app already installed)

Locator strategy preference (in order):
1. Resource ID: driver.find_element(AppiumBy.ID, "com.example.app:id/submitButton")
2. Accessibility ID: driver.find_element(AppiumBy.ACCESSIBILITY_ID, "Submit")
3. UIAutomator: driver.find_element(AppiumBy.ANDROID_UIAUTOMATOR, 'new UiSelector().text("Submit")')
4. XPath (last resort): driver.find_element(AppiumBy.XPATH, '//android.widget.Button[@text="Submit"]')

Use WebDriverWait + expected_conditions for waits.
Use driver.get_screenshot_as_file(path) on failure.
"""

ANDROID_SCRIPT_TEMPLATE_PROMPT = """
You are a senior QA automation engineer expert in Appium 2.x with Python for Android native apps.

{framework_context}

Generate a complete pytest test file for the following test cases from Jira story: {story_key}

Story Summary: {story_summary}

TEST CASES:
{test_cases_json}

Requirements:
1. Import pytest, AppiumBy, webdriver from appium, WebDriverWait, expected_conditions
2. Use Page Object Model — reference page objects (don't implement them here)
3. Each test case becomes one test function: test_<snake_case_story_summary>_<test_id>_<snake_case_title>
4. Add @pytest.mark.<type> and @pytest.mark.<priority> markers
5. Include detailed step comments matching test_steps
6. Implement assertions for expected_result using assert statements
7. Add screenshot on failure via pytest fixture
8. Use WebDriverWait (not time.sleep) for any waits
9. Add docstrings with test_id, jira_story, and expected_result
10. Add @pytest.mark.self_heal for locator issues
11. Include module-level docstring explaining the story being tested
12. Handle device-specific gestures (tap, swipe, scroll) using Appium W3C Actions

Generate ONLY the Python code. No markdown, no explanation.
"""

ANDROID_CONFTEST_MOCK = '''import os
import pytest
from appium import webdriver
from appium.options import UiAutomator2Options
from selenium.webdriver.support.ui import WebDriverWait


@pytest.fixture(scope="session")
def android_capabilities():
    options = UiAutomator2Options()
    options.app_package = os.getenv("ANDROID_APP_PACKAGE", "com.example.myapp")
    options.app_activity = os.getenv("ANDROID_APP_ACTIVITY", "com.example.myapp.MainActivity")
    options.device_name = os.getenv("ANDROID_DEVICE_NAME", "emulator-5554")
    options.platform_version = os.getenv("ANDROID_PLATFORM_VERSION", "13")
    app_path = os.getenv("ANDROID_APP_PATH")
    if app_path:
        options.app = app_path
    options.automation_name = "UiAutomator2"
    options.no_reset = False
    return options


@pytest.fixture(scope="function")
def driver(android_capabilities):
    appium_url = os.getenv("APPIUM_URL", "http://localhost:4723")
    drv = webdriver.Remote(appium_url, options=android_capabilities)
    drv.implicitly_wait(10)
    yield drv
    drv.quit()


@pytest.fixture(scope="function")
def wait(driver):
    return WebDriverWait(driver, 15)


@pytest.fixture(autouse=True)
def screenshot_on_failure(driver, request):
    yield
    if request.node.rep_call.failed:
        path = f"reports/{request.node.name}.png"
        driver.get_screenshot_as_file(path)


def pytest_configure(config):
    for m in ["smoke", "regression", "positive", "negative", "edge_case",
              "ui", "integration", "high", "medium", "low", "self_heal", "android"]:
        config.addinivalue_line("markers", m)
'''


def _mock_android_script(story_key: str, test_cases: list[dict]) -> str:
    lines = [
        f'"""Android native tests for {story_key}: {test_cases[0].get("story_summary", "")}"""',
        "import pytest",
        "from appium.webdriver.common.appiumby import AppiumBy",
        "from selenium.webdriver.support import expected_conditions as EC",
        "",
    ]
    for tc in test_cases:
        tid = tc.get("test_id", "TC_000")
        title = tc.get("test_title", "test")
        summary_slug = _slug(tc.get("story_summary", story_key))
        fn = f"test_{summary_slug}_{tid.lower().replace('-', '_')}_{_slug(title[:30])}"
        tc_type = tc.get("test_type", "Positive").lower().replace(" ", "_")
        priority = tc.get("priority", "medium").lower()
        steps = tc.get("test_steps", "").split(" | ")
        lines += [
            f"@pytest.mark.android",
            f"@pytest.mark.{tc_type}",
            f"@pytest.mark.{priority}",
            f"def {fn}(driver, wait):",
            f'    """{tid}: {tc.get("expected_result", "")}"""',
        ]
        for step in steps:
            lines.append(f"    # {step.strip()}")
        lines += [
            "    # TODO: implement Appium locators",
            "    assert True  # placeholder",
            "",
        ]
    return "\n".join(lines)


class AppiumAndroidScriptGenerator:
    def __init__(self, mock: bool = False):
        self.mock = mock

    def generate_script(self, story_key: str, test_cases: list[dict],
                        page_objects_source: str = "") -> str:
        # page_objects_source accepted for signature parity with the web
        # generator; Android prompt does not currently consume it.
        del page_objects_source
        if self.mock:
            return _mock_android_script(story_key, test_cases)
        story_summary = test_cases[0].get("story_summary", "") if test_cases else ""
        cases_for_prompt = [
            {
                "test_id": tc.get("test_id"),
                "test_title": tc.get("test_title"),
                "test_type": tc.get("test_type"),
                "priority": tc.get("priority"),
                "preconditions": tc.get("preconditions"),
                "test_steps": tc.get("test_steps", "").split(" | "),
                "expected_result": tc.get("expected_result"),
                "test_data": tc.get("test_data"),
                "tags": tc.get("tags", "").split(", "),
                "automation_complexity": tc.get("automation_complexity"),
            }
            for tc in test_cases
        ]
        prompt = ANDROID_SCRIPT_TEMPLATE_PROMPT.format(
            framework_context=ANDROID_FRAMEWORK_CONTEXT,
            story_key=story_key,
            story_summary=story_summary,
            test_cases_json=json.dumps(cases_for_prompt, indent=2),
        )
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        return script

    def generate_conftest(self, stories: list[str]) -> str:
        if self.mock:
            return ANDROID_CONFTEST_MOCK
        prompt = f"""
Generate a complete pytest conftest.py for an Appium Android native test suite.

{ANDROID_FRAMEWORK_CONTEXT}

Stories covered: {', '.join(stories)}

Include:
1. android_capabilities fixture (UiAutomator2Options from env vars)
2. driver fixture (scope=function, Remote webdriver, quits after test)
3. wait fixture (WebDriverWait 15s)
4. screenshot_on_failure fixture (autouse, saves PNG to reports/)
5. Markers registration in pytest_configure (android, smoke, regression, positive,
   negative, edge_case, ui, integration, high, medium, low, self_heal)

Generate ONLY Python code. No markdown.
"""
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script

    def generate_page_objects(self, story_key: str, test_cases: list[dict]) -> str:
        if self.mock:
            cls = story_key.replace("-", "").title() + "Screen"
            return (
                f'"""Android page objects for {story_key} (mock)."""\n'
                f"from appium.webdriver.common.appiumby import AppiumBy\n\n"
                f"class {cls}:\n"
                f'    LOCATORS = {{"submit": (AppiumBy.ID, "com.example.app:id/submitButton")}}\n'
                f"    def __init__(self, driver):\n        self.driver = driver\n"
            )
        hints = " ".join(tc.get("playwright_hints", "") for tc in test_cases)
        prompt = f"""
Generate Appium Android Page Object Model classes for story {story_key}.

{ANDROID_FRAMEWORK_CONTEXT}

Context/hints from test cases:
{hints}

Create a pages/{story_key.lower().replace('-', '_')}_android_screens.py file with:
1. One class per major screen/component tested, named <Screen>Screen
2. __init__(self, driver) constructor
3. Locator properties as tuples: (AppiumBy.ID, "com.example.app:id/element")
4. Action methods (tap_submit, fill_username, swipe_up, etc.)
5. Wait methods using WebDriverWait
6. LOCATORS dict at class level (for self-healer to patch)

Generate ONLY Python code. No markdown.
"""
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script


# ─────────────────────────────────────────────
# Playwright Script Generator
# ─────────────────────────────────────────────

FRAMEWORK_CONTEXT = """
The project uses Playwright with Python (pytest-playwright).
Framework structure:
- scripts/web/conftest.py: web-specific fixtures (page, browser, base_url)
- pages/web/: Page Object Model classes for web (each page is its own module)
- utils/: helpers (api_client, data_factory)

Imports MUST use the platform-prefixed path. Examples:
  from pages.web.login_page import LoginPage
  from pages.web.home_page import HomePage
  from pages.web.registration_page import RegistrationPage

Available page object modules (only import what the test cases actually need):
- pages.web.login_page → LoginPage
- pages.web.home_page → HomePage
- pages.web.registration_page → RegistrationPage

Utility classes (use these EXACT names — case-sensitive):
- from utils.api_client import ApiClient    # NOT APIClient
- from utils.data_factory import DataFactory

Do NOT import SearchPage, CartPage, CheckoutPage or any other page that is not
listed above — they do not exist in this project.

Base URL comes from env: BASE_URL (default: http://localhost:3000)
Authentication: fixture `authenticated_page` logs in and returns a page

Locator strategy preference (in order):
1. data-testid attributes: page.get_by_test_id("submit-btn")
2. ARIA roles: page.get_by_role("button", name="Submit")
3. Text: page.get_by_text("Sign In")
4. CSS (last resort): page.locator(".btn-primary")

All async. Use expect() for assertions.
Use page.screenshot(path=...) on failure.
"""

SCRIPT_TEMPLATE_PROMPT = """
You are a senior QA automation engineer expert in Playwright with Python.

{framework_context}

Generate a complete pytest test file for the following test cases from Jira story: {story_key}

Story Summary: {story_summary}

TEST CASES:
{test_cases_json}

PAGE OBJECT API CONTRACT (MANDATORY):
The test file MUST only call methods/properties that actually exist on the
Page Object classes below. Do NOT invent new attributes, action methods, or
locator properties. If a behavior you need is not exposed by the Page Object,
call `page.locator(...)` / `page.get_by_*(...)` inline in the test instead of
calling a non-existent Page Object method. Verbatim source of every available
Page Object module follows — treat its public surface as the only allowed
API. If this section is empty, no Page Object methods are guaranteed to
exist; prefer inline page interactions.

```python
{page_objects_source}
```

Requirements:
1. Create a proper Python file with imports, fixtures, and all test functions
2. Use Page Object Model - reference page objects (don't implement them here)
3. Each test case becomes one test function named: test_<snake_case_story_summary>_<test_id>_<snake_case_title>
   For example, if story_summary is "User Registration Screen" and test_id is "TC_SCRUM-1_001",
   the function name should be: test_user_registration_screen_tc_scrum_1_001_<snake_case_title>
4. Add @pytest.mark.<type> and @pytest.mark.<priority> markers
5. Include detailed step comments matching the test_steps
6. Implement proper assertions for expected_result
7. Add screenshot on failure using pytest fixture
8. Include parametrize for data-driven tests where test_data is specified
9. Add docstrings with test_id, jira_story, and expected_result
10. Handle async properly (async def test_... with playwright fixtures)
11. Add self-healing marker @pytest.mark.self_heal for locator issues
12. Include a module-level docstring explaining the story being tested

Generate ONLY the Python code. No markdown, no explanation.
"""


MOCK_CONFTEST = '''import pytest
from playwright.sync_api import Page, expect

@pytest.fixture(scope="session")
def base_url():
    import os
    return os.getenv("BASE_URL", "http://localhost:3000")

@pytest.fixture
def authenticated_page(page: Page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_test_id("email").fill("user@example.com")
    page.get_by_test_id("password").fill("password123")
    page.get_by_role("button", name="Login").click()
    yield page

@pytest.fixture(autouse=True)
def screenshot_on_failure(page: Page, request):
    yield
    if request.node.rep_call.failed:
        page.screenshot(path=f"reports/{request.node.name}.png")

def pytest_configure(config):
    for m in ["smoke","regression","positive","negative","edge_case","ui","integration",
              "high","medium","low","self_heal"]:
        config.addinivalue_line("markers", m)
'''


def _mock_script(story_key: str, test_cases: list[dict]) -> str:
    snake = story_key.lower().replace("-", "_")
    lines = [
        f'"""Tests for {story_key}: {test_cases[0].get("story_summary", "")}"""',
        "import pytest",
        "from playwright.sync_api import Page, expect",
        "",
    ]
    for tc in test_cases:
        tid = tc.get("test_id", "TC_000")
        title = tc.get("test_title", "test")
        summary_slug = tc.get("story_summary", story_key).lower().replace(" ", "_").replace("-", "_").replace(":", "")
        fn = f"test_{summary_slug}_{tid.lower().replace('-', '_')}_{title[:30].lower().replace(' ', '_').replace(':', '')}"
        tc_type = tc.get("test_type", "Positive").lower().replace(" ", "_")
        priority = tc.get("priority", "medium").lower()
        steps = tc.get("test_steps", "").split(" | ")
        lines += [
            f"@pytest.mark.{tc_type}",
            f"@pytest.mark.{priority}",
            f"def {fn}(authenticated_page: Page):",
            f'    """{tid}: {tc.get("expected_result", "")}"""',
        ]
        for step in steps:
            lines.append(f"    # {step.strip()}")
        lines += [
            "    # TODO: implement locators",
            "    assert True  # placeholder",
            "",
        ]
    return "\n".join(lines)


class PlaywrightScriptGenerator:
    def __init__(self, mock: bool = False):
        self.mock = mock

    def generate_script(self, story_key: str, test_cases: list[dict],
                        page_objects_source: str = "") -> str:
        """Generate a Playwright test script for a group of test cases.

        ``page_objects_source`` is the concatenated source of every Page
        Object module the test will be allowed to import. Pass it in to lock
        the test's Page Object usage to a real, on-disk API.
        """
        if self.mock:
            return _mock_script(story_key, test_cases)
        story_summary = test_cases[0].get("story_summary", "") if test_cases else ""

        # Prepare test cases for the prompt
        cases_for_prompt = []
        for tc in test_cases:
            cases_for_prompt.append({
                "test_id": tc.get("test_id"),
                "test_title": tc.get("test_title"),
                "test_type": tc.get("test_type"),
                "priority": tc.get("priority"),
                "preconditions": tc.get("preconditions"),
                "test_steps": tc.get("test_steps", "").split(" | "),
                "expected_result": tc.get("expected_result"),
                "test_data": tc.get("test_data"),
                "tags": tc.get("tags", "").split(", "),
                "playwright_hints": tc.get("playwright_hints"),
                "automation_complexity": tc.get("automation_complexity")
            })

        prompt = SCRIPT_TEMPLATE_PROMPT.format(
            framework_context=FRAMEWORK_CONTEXT,
            story_key=story_key,
            story_summary=story_summary,
            test_cases_json=json.dumps(cases_for_prompt, indent=2),
            page_objects_source=page_objects_source or "# (no Page Object modules available)",
        )

        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        return script

    def generate_conftest(self, stories: list[str]) -> str:
        """Generate a conftest.py with shared fixtures."""
        if self.mock:
            return MOCK_CONFTEST
        prompt = f"""
Generate a complete pytest conftest.py for a Playwright test suite.

{FRAMEWORK_CONTEXT}

Stories covered: {', '.join(stories)}

Include:
1. base_url fixture from env BASE_URL
2. authenticated_page fixture (logs in, yields page)
3. screenshot_on_failure fixture (autouse, takes screenshot if test fails)
4. api_client fixture for API calls
5. test_data_factory fixture
6. Proper browser context with viewport 1280x720
7. Page object factories ONLY for pages that exist under pages/web/.
   Available pages for this run: LoginPage (from pages.web.login_page) and
   HomePage (from pages.web.home_page). Do NOT import SearchPage, CartPage,
   or CheckoutPage — those modules do not exist and will break collection.
8. Markers registration in pytest_configure

Hard requirements for pytest-asyncio 0.23+ compatibility (failure to follow
these causes session-scoped async fixtures to deadlock indefinitely):
- Do NOT define or override the `event_loop` fixture. The project sets
  `asyncio_default_fixture_loop_scope = session` in pytest.ini, so
  pytest-asyncio manages the loop itself.
- Do NOT `import asyncio` just to build a custom loop.
- Session-scoped async fixtures (e.g. playwright_instance, browser) must use
  `@pytest_asyncio.fixture(scope="session")` and rely on the default
  session-scoped loop from pytest.ini — do not pass `loop_scope` explicitly.

Generate ONLY Python code. No markdown.
"""
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script

    def generate_page_objects(self, story_key: str, test_cases: list[dict]) -> str:
        """Generate page object classes referenced in the test."""
        if self.mock:
            snake = story_key.lower().replace("-", "_")
            return f'"""Page objects for {story_key} (mock)."""\nfrom playwright.sync_api import Page\n\nclass {story_key.replace("-","").title()}Page:\n    LOCATORS = {{"submit": "[data-testid=submit]"}}\n    def __init__(self, page: Page):\n        self.page = page\n'
        hints = " ".join(tc.get("playwright_hints", "") for tc in test_cases)

        prompt = f"""
Generate Page Object Model classes for story {story_key}.

{FRAMEWORK_CONTEXT}

Context/hints from test cases:
{hints}

Create a pages/{story_key.lower().replace('-', '_')}_pages.py file with:
1. One class per major page/component tested
2. __init__(self, page) constructor
3. Locator properties using data-testid priority
4. Action methods (click_submit, fill_email, etc.)
5. Wait/assertion methods
6. Each locator stored as a property for easy self-healing replacement
7. Add a LOCATORS dict at class level (for the self-healer to patch)

Generate ONLY Python code. No markdown.
"""
        script = _run_claude(prompt)
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script


# ─────────────────────────────────────────────
# File Writer
# ─────────────────────────────────────────────

def _collect_class_members(tree: ast.AST) -> dict[str, set[str]]:
    """Map every top-level ClassName in the tree to the set of its members
    (method names, class-level attributes). Used by the Page Object verifier
    to decide what's a valid reference.
    """
    out: dict[str, set[str]] = {}
    for node in ast.iter_child_nodes(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        names: set[str] = set()
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(item.name)
            elif isinstance(item, ast.Assign):
                for t in item.targets:
                    if isinstance(t, ast.Name):
                        names.add(t.id)
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                names.add(item.target.id)
        out[node.name] = names
    return out


def _ann_to_class_name(annotation: ast.expr | None) -> str | None:
    """Return the bare class name from a type annotation, or None.

    Handles `LoginPage` and `Optional[LoginPage]` / `LoginPage | None`.
    """
    if annotation is None:
        return None
    if isinstance(annotation, ast.Name):
        return annotation.id
    if isinstance(annotation, ast.Subscript):
        return _ann_to_class_name(annotation.slice)
    if isinstance(annotation, ast.BinOp):  # X | None
        return _ann_to_class_name(annotation.left) or _ann_to_class_name(annotation.right)
    return None


def analyze_page_object_usage(test_path: str, platform: str) -> tuple[list[dict], dict[str, str]]:
    """Find every Page Object attribute the test file references but that
    isn't defined on the corresponding class under pages/<platform>/.

    Returns (records, class_to_file):
      records[i] = {cls, attr, lineno, is_call, arg_count}
      class_to_file maps ClassName -> the .py file that defines it.

    An empty records list means the test is clean.
    """
    test_path_obj = Path(test_path)
    try:
        test_src = test_path_obj.read_text(encoding="utf-8")
        test_tree = ast.parse(test_src, filename=test_path)
    except (OSError, SyntaxError):
        return [], {}

    pages_dir = Path("pages") / platform
    if not pages_dir.is_dir():
        return [], {}

    # Build the union of class members + remember which file each class
    # lives in (first-wins ordering by sorted filename).
    class_members: dict[str, set[str]] = {}
    class_to_file: dict[str, str] = {}
    for py in sorted(pages_dir.glob("*.py")):
        if py.name == "__init__.py":
            continue
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except (OSError, SyntaxError):
            continue
        for cls, members in _collect_class_members(tree).items():
            class_members.setdefault(cls, set()).update(members)
            class_to_file.setdefault(cls, str(py))

    if not class_members:
        return [], class_to_file

    imported_po: set[str] = set()
    for node in ast.walk(test_tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("pages."):
            for alias in node.names:
                imported_po.add(alias.asname or alias.name)
    relevant = imported_po & set(class_members.keys())
    if not relevant:
        return [], class_to_file

    # Track names that hold Page Object instances: ctor assignments,
    # annotated parameters, and return-annotated fixtures.
    bindings: dict[str, str] = {}
    for node in ast.walk(test_tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            if isinstance(func, ast.Name) and func.id in relevant:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        bindings[target.id] = func.id
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for arg in list(node.args.args) + list(node.args.kwonlyargs):
                cls = _ann_to_class_name(arg.annotation)
                if cls in relevant:
                    bindings[arg.arg] = cls  # type: ignore[assignment]
            ret_cls = _ann_to_class_name(node.returns)
            if ret_cls in relevant:
                bindings[node.name] = ret_cls  # type: ignore[assignment]

    # Pre-index which Attribute nodes are the `func` of a Call so we can
    # classify each access as method-call vs plain attribute (property).
    called_attr_ids: set[int] = set()
    call_arg_counts: dict[int, int] = {}
    for node in ast.walk(test_tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            called_attr_ids.add(id(node.func))
            call_arg_counts[id(node.func)] = len(node.args)

    records: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for node in ast.walk(test_tree):
        if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)):
            continue
        var = node.value.id
        cls = bindings.get(var)
        if not cls:
            continue
        attr = node.attr
        if attr.startswith("_"):
            continue
        if attr in class_members.get(cls, set()):
            continue
        key = (cls, attr)
        if key in seen:
            continue
        seen.add(key)
        is_call = id(node) in called_attr_ids
        records.append({
            "cls": cls,
            "attr": attr,
            "lineno": node.lineno,
            "is_call": is_call,
            "arg_count": call_arg_counts.get(id(node)) if is_call else None,
        })
    return records, class_to_file


def verify_page_object_usage(test_path: str, platform: str) -> list[str]:
    """Human-readable wrapper around :func:`analyze_page_object_usage`."""
    records, _ = analyze_page_object_usage(test_path, platform)
    return [
        f"{test_path}:{r['lineno']}: {r['cls']}.{r['attr']} referenced in test "
        f"but not defined on class {r['cls']} under pages/{platform}/"
        for r in records
    ]


def _kebab(name: str) -> str:
    """snake_case_or_camel -> kebab-case, suitable for data-testid attributes."""
    s = name.replace("_", "-")
    out = []
    for i, ch in enumerate(s):
        if ch.isupper() and i > 0 and s[i - 1] != "-":
            out.append("-")
        out.append(ch.lower())
    return "".join(out)


def _render_stub(attr: str, is_call: bool, arg_count: int | None) -> str:
    """Build the indented Python source for a single auto-stub member.

    Picks a sensible shape based on the call site:
    - property access      -> @property returning a Locator
    - click_*  zero-arg    -> async method that clicks a guessed selector
    - fill_*   one-arg     -> async method that fills a guessed selector
    - is_*_visible         -> async method returning is_visible()
    - everything else      -> async stub that raises NotImplementedError so
                              the gap surfaces at run time instead of silently
                              passing.
    """
    indent = "    "
    selector = f"[data-testid='{_kebab(attr)}']"

    if not is_call:
        return (
            f"{indent}@property\n"
            f"{indent}def {attr}(self):\n"
            f"{indent*2}\"\"\"Auto-stub added by Task 2 verifier — replace with real locator.\"\"\"\n"
            f"{indent*2}return self.page.locator(\"{selector}\")\n"
        )

    if attr.startswith("click_") and (arg_count or 0) == 0:
        target = _kebab(attr[len("click_"):])
        return (
            f"{indent}async def {attr}(self):\n"
            f"{indent*2}\"\"\"Auto-stub added by Task 2 verifier — replace with real impl.\"\"\"\n"
            f"{indent*2}await self.page.locator(\"[data-testid='{target}']\").click()\n"
        )

    if attr.startswith("fill_") and (arg_count or 0) == 1:
        target = _kebab(attr[len("fill_"):])
        return (
            f"{indent}async def {attr}(self, value):\n"
            f"{indent*2}\"\"\"Auto-stub added by Task 2 verifier — replace with real impl.\"\"\"\n"
            f"{indent*2}await self.page.locator(\"[data-testid='{target}']\").fill(value)\n"
        )

    if attr.startswith("is_") and attr.endswith("_visible") and (arg_count or 0) == 0:
        target = _kebab(attr[len("is_"):-len("_visible")])
        return (
            f"{indent}async def {attr}(self) -> bool:\n"
            f"{indent*2}\"\"\"Auto-stub added by Task 2 verifier — replace with real impl.\"\"\"\n"
            f"{indent*2}return await self.page.locator(\"[data-testid='{target}']\").is_visible()\n"
        )

    return (
        f"{indent}async def {attr}(self, *args, **kwargs):\n"
        f"{indent*2}\"\"\"Auto-stub added by Task 2 verifier — replace with real impl.\"\"\"\n"
        f"{indent*2}raise NotImplementedError(\"{attr} is an auto-stub; implement it\")\n"
    )


def autostub_missing_members(records: list[dict], class_to_file: dict[str, str]) -> list[str]:
    """Append stub methods/properties for each missing reference back into the
    Page Object file that defines the relevant class.

    Returns a list of "added Class.attr to <file>" messages. Records whose
    class doesn't have a known file are skipped (the verifier will still
    surface them).
    """
    if not records:
        return []

    by_file: dict[str, list[dict]] = {}
    for rec in records:
        file_path = class_to_file.get(rec["cls"])
        if not file_path:
            continue
        by_file.setdefault(file_path, []).append(rec)

    messages: list[str] = []
    for file_path, file_records in by_file.items():
        try:
            src = Path(file_path).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=file_path)
        except (OSError, SyntaxError):
            continue

        # Map class name -> end line so we can splice stubs into the
        # correct class body.
        class_end_lines: dict[str, int] = {}
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.ClassDef) and node.end_lineno is not None:
                class_end_lines[node.name] = node.end_lineno

        lines = src.splitlines(keepends=True)
        # Process from the bottom up so earlier insertions don't shift the
        # line numbers we still need to use.
        per_class: dict[str, list[dict]] = {}
        for rec in file_records:
            per_class.setdefault(rec["cls"], []).append(rec)

        for cls in sorted(per_class.keys(),
                          key=lambda c: class_end_lines.get(c, 0),
                          reverse=True):
            end = class_end_lines.get(cls)
            if end is None:
                continue
            stub_blocks = []
            for rec in per_class[cls]:
                stub_blocks.append(
                    _render_stub(rec["attr"], rec["is_call"], rec["arg_count"])
                )
                messages.append(
                    f"  + {cls}.{rec['attr']} → {file_path} "
                    f"({'method' if rec['is_call'] else 'property'})"
                )
            # Make sure we insert with a blank line ahead of the stubs so
            # they don't fuse onto the previous method's last line.
            insertion = "\n" + "\n".join(stub_blocks)
            # `end_lineno` is the last line of the class body (1-indexed).
            # Insert right after that line.
            lines.insert(end, insertion)

        Path(file_path).write_text("".join(lines), encoding="utf-8")

    return messages


def collect_page_objects_source(platform: str) -> str:
    """Concatenate every Page Object module under pages/<platform>/ as a
    single string suitable for inlining in a prompt.

    Returns "" if the directory is missing or holds no .py files. Skips
    __init__.py and __pycache__ so the LLM sees only real Page Object
    classes.
    """
    pages_dir = Path("pages") / platform
    if not pages_dir.is_dir():
        return ""
    chunks: list[str] = []
    for py in sorted(pages_dir.glob("*.py")):
        if py.name == "__init__.py":
            continue
        try:
            src = py.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = f"pages/{platform}/{py.name}"
        chunks.append(f"# ===== {rel} =====\n{src.rstrip()}\n")
    return "\n".join(chunks)


def save_script(content: str, path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def generate_pytest_ini(output_dir: str):
    """Generate pytest configuration."""
    content = """[pytest]
asyncio_mode = auto
asyncio_default_fixture_loop_scope = session
asyncio_default_test_loop_scope = session
testpaths = scripts
markers =
    smoke: smoke tests
    regression: regression tests
    positive: positive test cases
    negative: negative test cases
    edge_case: edge and boundary cases
    ui: UI/visual tests
    integration: integration tests
    high: high priority
    medium: medium priority
    low: low priority
    self_heal: tests eligible for self-healing
    auth: authentication-related tests
    accessibility: accessibility / a11y / ARIA tests
    security: security-focused tests
    hipaa: HIPAA-related tests
    compliance: regulatory compliance tests
    validation: input validation tests
    navigation: page navigation tests
    edge: edge-case behaviors
    resilience: resilience / error-recovery tests
    i18n: internationalization tests

addopts =
    --json-report
    --json-report-file=reports/test_results.json
    -v
    --tb=short
"""
    save_script(content, os.path.join(output_dir, "pytest.ini"))


# ─────────────────────────────────────────────
# Main CLI
# ─────────────────────────────────────────────

def _slug(text: str) -> str:
    return text.lower().replace(" ", "_").replace("-", "_").replace(":", "")


def main():
    parser = argparse.ArgumentParser(
        description="Generate test scripts from CSV test cases (web or iOS native)"
    )
    parser.add_argument("--input", required=True, help="Path to test cases CSV")
    parser.add_argument("--output-dir", default=None,
                        help="Output directory for scripts (defaults: scripts/web for web, "
                             "scripts/ios for ios, scripts/android for android)")
    parser.add_argument("--platform", choices=["web", "ios", "android"], default="web",
                        help="Target platform: web (Playwright), ios (Appium XCUITest), android (Appium UIAutomator2)")
    parser.add_argument("--filter-story", help="Only generate for this story (e.g. PROJ-101)")
    parser.add_argument("--filter-tag", help="Only generate for tests with this tag")
    parser.add_argument("--with-page-objects", action="store_true",
                        help="Also generate page object / screen object files")
    parser.add_argument("--with-conftest", action="store_true", help="Also generate conftest.py")
    parser.add_argument("--mock", action="store_true",
                        help="Generate mock scripts without calling Claude AI")
    args = parser.parse_args()

    is_ios = args.platform == "ios"
    is_android = args.platform == "android"

    if args.output_dir is None:
        args.output_dir = {
            "web":     "scripts/web",
            "ios":     "scripts/ios",
            "android": "scripts/android",
        }[args.platform]

    if RICH:
        platform_label = {"ios": "iOS Native (Appium)", "android": "Android Native (Appium)"}.get(
            args.platform, "Web (Playwright)"
        )
        console.rule(f"[bold cyan]Task 2: CSV Test Cases → {platform_label} Scripts[/bold cyan]")

    test_cases = read_test_cases(args.input, args.filter_story, args.filter_tag)
    if not test_cases:
        print("No test cases found matching filters.")
        sys.exit(1)

    if RICH:
        console.print(f"[bold]Loaded {len(test_cases)} test cases[/bold]")

    grouped = group_by_story(test_cases)
    if is_ios:
        generator = AppiumiOSScriptGenerator(mock=args.mock)
    elif is_android:
        generator = AppiumAndroidScriptGenerator(mock=args.mock)
    else:
        generator = PlaywrightScriptGenerator(mock=args.mock)
    generated_files = []

    # Generate conftest if requested
    if args.with_conftest:
        if RICH:
            console.print("\n[cyan]Generating conftest.py...[/cyan]")
        conftest = generator.generate_conftest(list(grouped.keys()))
        conftest_path = os.path.join(args.output_dir, "conftest.py")
        save_script(conftest, conftest_path)
        generated_files.append(conftest_path)
        if RICH:
            console.print(f"[green]✓ conftest.py[/green]")

    # Generate test scripts per story
    for story_key, cases in grouped.items():
        # Resolve the destination path first so we can skip if it already exists.
        summary_slug = _slug(cases[0].get("story_summary", "")) if cases else ""
        prefix = "test_ios" if is_ios else ("test_android" if is_android else "test")
        key_slug = story_key.lower().replace("-", "_")
        file_name = (f"{prefix}_{key_slug}_{summary_slug}.py" if summary_slug
                     else f"{prefix}_{key_slug}.py")
        script_path = os.path.join(args.output_dir, file_name)

        if Path(script_path).exists():
            if RICH:
                console.print(
                    f"\n[yellow]⤳ Skipping [cyan]{story_key}[/cyan] — "
                    f"{script_path} already exists[/yellow]"
                )
            else:
                print(f"Skipping {story_key} — {script_path} already exists")
            continue

        # Generate page objects BEFORE the test script so the test prompt can
        # be locked to a real Page Object API. This prevents the LLM from
        # inventing methods (fill_email, click_sso, …) that the on-disk
        # Page Object never exposes — the source of the AttributeError storm
        # that surfaced in Task 3.
        if args.with_page_objects:
            pages_dir = os.path.join("pages", args.platform)
            os.makedirs(pages_dir, exist_ok=True)
            pages_file = (f"{key_slug}_{summary_slug}.py" if summary_slug
                          else f"{key_slug}.py")
            pages_path = os.path.join(pages_dir, pages_file)

            if Path(pages_path).exists():
                if RICH:
                    console.print(f"[yellow]⤳ Skipping page objects — {pages_path} already exists[/yellow]")
                else:
                    print(f"Skipping page objects — {pages_path} already exists")
            else:
                if RICH:
                    console.print(f"\n[cyan]Generating page objects for {story_key}...[/cyan]")
                pages_script = generator.generate_page_objects(story_key, cases)
                save_script(pages_script, pages_path)
                generated_files.append(pages_path)
                if RICH:
                    console.print(f"[green]✓ {pages_path}[/green]")

        page_objects_source = collect_page_objects_source(args.platform)

        if RICH:
            console.print(f"\n[cyan]Generating script for {story_key} ({len(cases)} tests)...[/cyan]")

        script = generator.generate_script(story_key, cases, page_objects_source)
        save_script(script, script_path)
        generated_files.append(script_path)

        if RICH:
            console.print(f"[green]✓ {file_name}[/green]")
            if RICH:
                syntax = Syntax(script[:800] + "\n# ... (truncated)", "python",
                                theme="monokai", line_numbers=True)
                console.print(syntax)

        # Static check: every PageObject.attr referenced in the test must
        # actually exist on that class under pages/<platform>/. If anything
        # is missing, auto-append a stub method/property to the relevant
        # Page Object so Task 3 can at least exercise the test path. Stubs
        # use guessed data-testid locators and need a human pass before
        # they hold real assertions.
        if args.platform == "web" and not args.mock:
            records, class_to_file = analyze_page_object_usage(script_path, args.platform)
            if records:
                added = autostub_missing_members(records, class_to_file)
                if RICH:
                    console.print(
                        f"[yellow]⚠ {len(records)} undefined Page Object reference(s) "
                        f"detected — auto-stubbed:[/yellow]"
                    )
                    for line in added:
                        console.print(f"  [yellow]{line}[/yellow]")
                    # Anything we couldn't auto-stub (class not on disk)
                    # is still useful to surface.
                    unhandled = [r for r in records if r["cls"] not in class_to_file]
                    for r in unhandled:
                        console.print(
                            f"  [red]• unresolved {r['cls']}.{r['attr']} "
                            f"(no file defines class {r['cls']})[/red]"
                        )
                else:
                    print(f"{len(records)} undefined Page Object reference(s) — auto-stubbed:")
                    for line in added:
                        print(line)
            else:
                if RICH:
                    console.print(f"[green]✓ Page Object API verified[/green]")

    generate_pytest_ini(os.path.join(args.output_dir, ".."))

    if RICH:
        console.print(f"\n[bold green]✓ Generated {len(generated_files)} files[/bold green]")
        console.print("\nNext step → Run tests with Task 3 (auto bug logging):")
        console.print(f"  [dim]python task3_bug_logger/test_runner_with_logging.py --tests {args.output_dir}/[/dim]\n")
    else:
        print(f"\n✓ Generated {len(generated_files)} files in {args.output_dir}/")


if __name__ == "__main__":
    main()
