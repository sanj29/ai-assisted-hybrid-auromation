"""
mobile/script_generator.py
Extends Task 2's PlaywrightScriptGenerator to also generate:
  - Native Appium test scripts (Android / iOS)
  - Hybrid test scripts (Appium shell + Playwright WebView)

Usage:
    python mobile/script_generator.py --input test_cases/test_cases.csv --platform android --app-type native
    python mobile/script_generator.py --input test_cases/test_cases.csv --platform ios     --app-type hybrid
    python mobile/script_generator.py --input test_cases/test_cases.csv --platform both    --app-type native
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config

try:
    import anthropic
except ImportError:
    print("Install: pip install anthropic")
    sys.exit(1)

try:
    from rich.console import Console
    from rich.syntax import Syntax
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


# ─────────────────────────────────────────────────────────────
# Framework context strings injected into AI prompts
# ─────────────────────────────────────────────────────────────

NATIVE_ANDROID_CONTEXT = """
FRAMEWORK: Appium Python + pytest (native Android)
  - Driver fixture: native_android_driver (MobileDriver wrapper)
  - Base page: mobile.pages.base_page.MobileBasePage
  - Locator dict: LOCATORS = { "name": (AppiumBy.ACCESSIBILITY_ID, "value") }
  - Methods: .tap(name), .type_text(name, text), .get_text(name), .is_displayed(name)
  - Swipe: driver.swipe_up() / driver.swipe_down()
  - Wait: WebDriverWait(driver.driver, timeout)

LOCATOR PRIORITY (best → worst):
  1. AppiumBy.ACCESSIBILITY_ID  — maps to contentDescription / accessibilityLabel
  2. AppiumBy.ID                — resource-id: "com.example:id/elementId"
  3. AppiumBy.XPATH             — use sparingly, fragile
  4. AppiumBy.ANDROID_UIAUTOMATOR — UiSelector() for scroll or complex queries

IMPORT BLOCK:
  import pytest
  from appium.webdriver.common.appiumby import AppiumBy
  from mobile.pages.base_page import MobileBasePage
  from mobile.driver_factory import MobileDriver
"""

NATIVE_IOS_CONTEXT = """
FRAMEWORK: Appium Python + pytest (native iOS)
  - Driver fixture: native_ios_driver (MobileDriver wrapper)
  - Base page: mobile.pages.base_page.MobileBasePage
  - Locator dict: LOCATORS = { "name": (AppiumBy.ACCESSIBILITY_ID, "value") }
  - Methods: .tap(name), .type_text(name, text), .get_text(name), .is_displayed(name)

LOCATOR PRIORITY (best → worst):
  1. AppiumBy.ACCESSIBILITY_ID — accessibilityLabel / accessibilityIdentifier
  2. AppiumBy.IOS_PREDICATE    — "name == 'Submit'" or "type == 'XCUIElementTypeButton'"
  3. AppiumBy.IOS_CLASS_CHAIN  — "**/XCUIElementTypeButton[`name == 'Login'`]"
  4. AppiumBy.XPATH            — avoid

IMPORT BLOCK:
  import pytest
  from appium.webdriver.common.appiumby import AppiumBy
  from mobile.pages.base_page import MobileBasePage
  from mobile.driver_factory import MobileDriver
"""

HYBRID_CONTEXT = """
FRAMEWORK: Appium (shell) + Playwright (WebView) + pytest
  - Driver fixture: hybrid_{platform}_driver (MobileDriver)
  - WebView fixture: webview_page (returns a Playwright Page)
  - Base native page: mobile.pages.base_page.MobileBasePage
  - Base hybrid page: mobile.pages.base_page.HybridBasePage  (uses Playwright)

TEST STRUCTURE FOR HYBRID:
  - Use native_driver to interact with app chrome (nav bars, permissions, OS dialogs)
  - Call driver.switch_to_webview() then driver.attach_playwright_to_webview()
  - Use Playwright Page for all WebView content
  - Call driver.switch_to_native() to return to native layer

LOCATOR PRIORITY for WebView (Playwright):
  1. [data-testid='...']  — most stable
  2. get_by_role(role, name='...')
  3. get_by_text('...')
  4. CSS selector  — last resort

IMPORT BLOCK:
  import pytest
  from playwright.sync_api import expect
  from mobile.pages.base_page import HybridBasePage
  from mobile.driver_factory import MobileDriver
"""


# ─────────────────────────────────────────────────────────────
# Generator
# ─────────────────────────────────────────────────────────────

SCRIPT_PROMPT = """
You are a senior mobile QA automation engineer.

{framework_context}

Generate a complete pytest test file for Jira story: {story_key}
Story: {story_summary}

TEST CASES:
{test_cases_json}

REQUIREMENTS:
1. Complete Python file with all imports
2. Use the Page Object pattern — reference page classes, don't implement them inline
3. One test function per test case: test_<test_id>_<snake_case_title>
4. Add @pytest.mark.<android|ios|native|hybrid> markers appropriately
5. Add @pytest.mark.self_heal where locators could break
6. Detailed step comments matching test_steps
7. Assertions matching expected_result
8. For hybrid tests: show the context-switch pattern explicitly
9. For native tests: use the LOCATORS dict approach — no hardcoded strings in test body
10. Handle OS-level interactions (permissions, alerts) with Appium Alert API where needed
11. Module-level docstring with story key, summary, platform, and app type
12. parametrize data-driven tests where test_data specifies multiple inputs

Generate ONLY the Python code. No markdown fences. No explanation.
"""

PAGE_OBJECT_PROMPT = """
You are a senior mobile QA automation engineer.

{framework_context}

Generate page object classes for story: {story_key}
Context from test cases: {hints}

REQUIREMENTS:
1. Extend MobileBasePage (native) or HybridBasePage (hybrid)
2. LOCATORS dict at class level with ALL selectors (so AI healer can patch them)
3. High-level action methods: login(), search(), add_to_cart() etc.
4. Assertion helpers: is_error_shown(), get_error_text() etc.
5. Include Android AND iOS locator variants where they differ
6. For hybrid: use data-testid selectors (most stable)
7. File-level docstring explaining which screen/flow this covers

Generate ONLY Python code. No markdown.
"""


class MobileScriptGenerator:
    """Generates Appium + hybrid Playwright test scripts from CSV test cases."""

    def __init__(self):
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)

    def _framework_context(self, platform: str, app_type: str) -> str:
        if app_type == "hybrid":
            return HYBRID_CONTEXT.replace("{platform}", platform)
        elif platform == "android":
            return NATIVE_ANDROID_CONTEXT
        else:
            return NATIVE_IOS_CONTEXT

    def generate_test_script(
        self,
        story_key: str,
        test_cases: list[dict],
        platform: str,
        app_type: str,
    ) -> str:
        """Generate a mobile test script for a story."""
        context = self._framework_context(platform, app_type)
        cases_for_prompt = [
            {
                "test_id":              tc.get("test_id"),
                "test_title":           tc.get("test_title"),
                "test_type":            tc.get("test_type"),
                "priority":             tc.get("priority"),
                "preconditions":        tc.get("preconditions"),
                "test_steps":           tc.get("test_steps", "").split(" | "),
                "expected_result":      tc.get("expected_result"),
                "test_data":            tc.get("test_data"),
                "tags":                 tc.get("tags", "").split(", "),
                "playwright_hints":     tc.get("playwright_hints"),
                "automation_complexity": tc.get("automation_complexity"),
            }
            for tc in test_cases
        ]
        story_summary = test_cases[0].get("story_summary", "") if test_cases else ""

        prompt = SCRIPT_PROMPT.format(
            framework_context=context,
            story_key=story_key,
            story_summary=story_summary,
            test_cases_json=json.dumps(cases_for_prompt, indent=2),
        )

        response = self.client.messages.create(
            model=config.claude_model,
            max_tokens=6000,
            messages=[{"role": "user", "content": prompt}],
        )
        script = response.content[0].text.strip()
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        return script

    def generate_page_objects(
        self,
        story_key: str,
        test_cases: list[dict],
        platform: str,
        app_type: str,
    ) -> str:
        """Generate page object classes for a story."""
        context = self._framework_context(platform, app_type)
        hints = " ".join(tc.get("playwright_hints", "") for tc in test_cases)

        prompt = PAGE_OBJECT_PROMPT.format(
            framework_context=context,
            story_key=story_key,
            hints=hints[:3000],
        )
        response = self.client.messages.create(
            model=config.claude_model,
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}],
        )
        script = response.content[0].text.strip()
        if script.startswith("```"):
            lines = script.split("\n")
            script = "\n".join(lines[1:-1])
        return script


# ─────────────────────────────────────────────────────────────
# File helpers
# ─────────────────────────────────────────────────────────────

def read_test_cases(csv_path: str, filter_story: str = None, filter_tag: str = None) -> list[dict]:
    test_cases = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if filter_story and row.get("jira_story") != filter_story:
                continue
            if filter_tag and filter_tag not in row.get("tags", ""):
                continue
            test_cases.append(row)
    return test_cases


def group_by_story(test_cases: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for tc in test_cases:
        groups.setdefault(tc.get("jira_story", "UNKNOWN"), []).append(tc)
    return groups


def save(content: str, path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


# ─────────────────────────────────────────────────────────────
# Main CLI
# ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Generate mobile (Appium + Playwright) test scripts from CSV")
    parser.add_argument("--input",         required=True,              help="Path to test cases CSV")
    parser.add_argument("--platform",      default="android",          choices=["android", "ios", "both"],
                        help="Target mobile platform")
    parser.add_argument("--app-type",      default="native",           choices=["native", "hybrid"],
                        help="App type: native (Appium only) or hybrid (Appium + Playwright WebView)")
    parser.add_argument("--output-dir",    default="mobile/scripts",   help="Output directory for generated scripts")
    parser.add_argument("--pages-dir",     default="mobile/pages",     help="Output directory for page objects")
    parser.add_argument("--filter-story",  help="Only generate for this story key")
    parser.add_argument("--filter-tag",    help="Only generate for tests with this tag")
    parser.add_argument("--with-pages",    action="store_true",        help="Also generate page object files")
    args = parser.parse_args()

    if RICH:
        console.rule("[bold cyan]Mobile Script Generator — Appium + Playwright[/bold cyan]")
        console.print(f"[dim]Platform: {args.platform} | App type: {args.app_type}[/dim]\n")

    test_cases = read_test_cases(args.input, args.filter_story, args.filter_tag)
    if not test_cases:
        print("No test cases found.")
        sys.exit(1)

    grouped = group_by_story(test_cases)
    generator = MobileScriptGenerator()
    generated = []

    platforms = ["android", "ios"] if args.platform == "both" else [args.platform]

    for platform in platforms:
        for story_key, cases in grouped.items():
            if RICH:
                console.print(f"\n[cyan]Generating {platform}/{args.app_type} script for {story_key} ({len(cases)} tests)...[/cyan]")

            script = generator.generate_test_script(story_key, cases, platform, args.app_type)
            suffix = f"_{platform}_{args.app_type}"
            fname = f"test_{story_key.lower().replace('-', '_')}{suffix}.py"
            path = os.path.join(args.output_dir, fname)
            save(script, path)
            generated.append(path)

            if RICH:
                console.print(f"[green]✓ {path}[/green]")

            if args.with_pages:
                if RICH:
                    console.print(f"  [dim]Generating page objects...[/dim]")
                pages_script = generator.generate_page_objects(story_key, cases, platform, args.app_type)
                pages_fname = f"{story_key.lower().replace('-', '_')}{suffix}_pages.py"
                pages_path = os.path.join(args.pages_dir, pages_fname)
                save(pages_script, pages_path)
                generated.append(pages_path)
                if RICH:
                    console.print(f"[green]  ✓ {pages_path}[/green]")

    if RICH:
        console.print(f"\n[bold green]✓ Generated {len(generated)} files[/bold green]")
        console.print("\nNext: Run tests with Appium server running:")
        console.print(f"  [dim]appium &[/dim]")
        console.print(f"  [dim]pytest {args.output_dir}/ -m {args.platform}[/dim]\n")
    else:
        print(f"\n✓ {len(generated)} files generated in {args.output_dir}/")


if __name__ == "__main__":
    main()
