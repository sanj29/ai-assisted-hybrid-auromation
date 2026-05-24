"""
mobile/self_healer.py
AI-powered self-healer for mobile tests.

Extends the web self-healer (task4) to handle:
  - Appium native locators: accessibility_id, resource-id, xpath, iOS predicate
  - Hybrid WebView locators: data-testid, CSS, ARIA roles (via Playwright)
  - LOCATORS dict patching in page object files
  - Screenshot + XML page source capture for AI context

Usage (standalone):
    python mobile/self_healer.py --test mobile/scripts/test_proj_101_android_native.py
                                 --traceback "path/to/traceback.txt"
                                 --platform android --app-type native

Or import in your healing runner:
    from mobile.self_healer import MobileLocatorHealer
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

try:
    from rich.console import Console
    from rich.syntax import Syntax
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


# ─────────────────────────────────────────────────────────────
# Failure detection patterns
# ─────────────────────────────────────────────────────────────

# Native Appium error patterns
NATIVE_LOCATOR_ERRORS = [
    r"NoSuchElementException",
    r"StaleElementReferenceException",
    r"ElementNotInteractableException",
    r"TimeoutException.*find element",
    r"An element could not be located",
    r"Unable to locate element",
    r"XPathLookupError",
    r"selector.*did not match any elements",
    r"element not found",
    r"InvalidSelectorException",
    r"accessibility id .* not found",
    r"resource-id .* not found",
    r"UiAutomator2.*No nodes",
    r"Could not find element with locator",
    r"XCUITest.*unable to find",
]

# Hybrid WebView error patterns (same as Playwright)
WEBVIEW_LOCATOR_ERRORS = [
    r"TimeoutError.*waiting for",
    r"locator.*timeout",
    r"strict mode violation",
    r"Element not found",
    r"No element found for selector",
    r"waiting for selector",
    r"selector.*did not match",
]

# Locator extraction from Python test code
NATIVE_LOCATOR_PATTERNS = [
    # LOCATORS dict entries: "key": (AppiumBy.ACCESSIBILITY_ID, "value")
    r'\(AppiumBy\.\w+,\s*["\']([^"\']+)["\']\)',
    r'AppiumBy\.ACCESSIBILITY_ID,\s*["\']([^"\']+)["\']',
    r'AppiumBy\.ID,\s*["\']([^"\']+)["\']',
    r'AppiumBy\.XPATH,\s*["\']([^"\']+)["\']',
    r'AppiumBy\.IOS_PREDICATE,\s*["\']([^"\']+)["\']',
    r'AppiumBy\.IOS_CLASS_CHAIN,\s*["\']([^"\']+)["\']',
    r'AppiumBy\.ANDROID_UIAUTOMATOR,\s*["\']([^"\']+)["\']',
    # Direct find_element calls
    r'find_element\(\s*["\']([^"\']+)["\']\s*,\s*["\']([^"\']+)["\']\)',
    # Common strings in error messages
    r'accessibility id ["\']([^"\']+)["\']',
    r'resource-id ["\']([^"\']+)["\']',
    r'Unable to locate.*["\']([^"\']+)["\']',
]

WEBVIEW_LOCATOR_PATTERNS = [
    r'page\.locator\(["\']([^"\']+)["\']\)',
    r'page\.get_by_test_id\(["\']([^"\']+)["\']\)',
    r'page\.get_by_role\(["\']([^"\']+)["\']',
    r'page\.get_by_text\(["\']([^"\']+)["\']\)',
    r'\[data-testid=["\']([^"\']+)["\']\]',
    r'\.locator\(["\']([^"\']+)["\']\)',
    r'waiting for.*selector.*["\']([^"\']+)["\']',
]


def is_native_locator_failure(traceback: str) -> bool:
    return any(re.search(p, traceback, re.IGNORECASE) for p in NATIVE_LOCATOR_ERRORS)


def is_webview_locator_failure(traceback: str) -> bool:
    return any(re.search(p, traceback, re.IGNORECASE) for p in WEBVIEW_LOCATOR_ERRORS)


def extract_native_locators(traceback: str, code: str) -> list[str]:
    combined = (traceback or "") + "\n" + (code or "")
    found = set()
    for pattern in NATIVE_LOCATOR_PATTERNS:
        for m in re.finditer(pattern, combined):
            for g in m.groups():
                if g and len(g) > 2:
                    found.add(g)
    return list(found)


def extract_webview_locators(traceback: str, code: str) -> list[str]:
    combined = (traceback or "") + "\n" + (code or "")
    found = set()
    for pattern in WEBVIEW_LOCATOR_PATTERNS:
        for m in re.finditer(pattern, combined):
            found.add(m.group(1))
    return list(found)


# ─────────────────────────────────────────────────────────────
# AI Healer
# ─────────────────────────────────────────────────────────────

NATIVE_HEAL_PROMPT = """
You are a mobile test automation expert specialising in Appium and self-healing tests.

A native mobile test is failing because this locator no longer works:
PLATFORM: {platform}
BROKEN LOCATOR TYPE: {locator_type}
BROKEN LOCATOR VALUE: {broken_value}

TEST CODE CONTEXT:
```python
{test_code}
```

ERROR TRACEBACK:
```
{traceback}
```

{page_source_section}

The locator may have changed because:
- Accessibility ID / content description was renamed
- Resource ID changed (refactor, new build)
- Element moved in the view hierarchy
- iOS predicate string conditions changed
- XPath structure changed after UI update

Suggest {max_suggestions} alternative Appium locators for {platform} that would find the same element.

LOCATOR PRIORITY ORDER (use this preference):
1. AppiumBy.ACCESSIBILITY_ID  — most stable across OS versions
2. AppiumBy.ID (android) / AppiumBy.IOS_PREDICATE (ios)
3. AppiumBy.XPATH             — last resort

Return a JSON array:
[
  {{
    "appium_by": "AppiumBy.ACCESSIBILITY_ID",
    "value": "login-submit-button",
    "full_expression": "(AppiumBy.ACCESSIBILITY_ID, \\"login-submit-button\\")",
    "strategy": "accessibility id",
    "confidence": 0.92,
    "rationale": "Matches label visible in page source"
  }},
  ...
]

Return ONLY valid JSON. No markdown.
"""

HYBRID_HEAL_PROMPT = """
You are a Playwright and mobile hybrid app expert.

A hybrid mobile test's WebView locator no longer works:
BROKEN LOCATOR: {broken_locator}

TEST CODE CONTEXT:
```python
{test_code}
```

ERROR:
```
{traceback}
```

{page_html_section}

Suggest {max_suggestions} alternative Playwright selectors.

PRIORITY ORDER:
1. [data-testid='...']         — most stable
2. get_by_role(role, name='...') — semantic
3. get_by_text('...')           — content-based
4. CSS selector                 — structural fallback

Return JSON array:
[
  {{
    "locator": "[data-testid=\\"login-submit\\"]",
    "playwright_code": "page.locator(\\"[data-testid=\\'login-submit\\']\\") ",
    "strategy": "data-testid",
    "confidence": 0.95,
    "rationale": "data-testid attributes are stable across refactors"
  }}
]

Return ONLY valid JSON. No markdown.
"""


class MobileLocatorHealer:
    """
    AI-powered locator healer for Appium native and hybrid WebView tests.
    Patches both test scripts and LOCATORS dicts in page object files.
    """

    def __init__(self):
        if not HAS_ANTHROPIC:
            raise ImportError("anthropic package required")
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.db_path = Path(config.reports_dir) / "mobile_healed_locators.json"
        self.db = self._load_db()

    def _load_db(self) -> dict:
        try:
            return json.loads(self.db_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save_db(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path.write_text(json.dumps(self.db, indent=2))

    # ── Native healing ─────────────────────────────────────────

    def heal_native(
        self,
        broken_value: str,
        locator_type: str,
        test_code: str,
        traceback: str,
        platform: str,
        page_source: str = "",
        max_suggestions: int = 5,
    ) -> list[dict]:
        """Get AI suggestions for a broken native Appium locator."""
        cache_key = f"native:{platform}:{locator_type}:{broken_value}"
        if cache_key in self.db:
            cached = self.db[cache_key]
            return [{"full_expression": cached, "strategy": "cache", "confidence": 1.0, "source": "cache"}]

        page_source_section = ""
        if page_source:
            page_source_section = f"APP PAGE SOURCE (XML, first 4000 chars):\n```xml\n{page_source[:4000]}\n```"

        prompt = NATIVE_HEAL_PROMPT.format(
            platform=platform,
            locator_type=locator_type,
            broken_value=broken_value,
            test_code=test_code[:2000],
            traceback=traceback[:1500],
            page_source_section=page_source_section,
            max_suggestions=max_suggestions,
        )

        response = self.client.messages.create(
            model=config.claude_model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:-1])
        try:
            suggestions = json.loads(text)
            for s in suggestions:
                s["source"] = "ai"
            return suggestions
        except json.JSONDecodeError:
            return []

    # ── Hybrid WebView healing ─────────────────────────────────

    def heal_webview(
        self,
        broken_locator: str,
        test_code: str,
        traceback: str,
        page_html: str = "",
        max_suggestions: int = 5,
    ) -> list[dict]:
        """Get AI suggestions for a broken Playwright WebView locator."""
        cache_key = f"webview:{broken_locator}"
        if cache_key in self.db:
            cached = self.db[cache_key]
            return [{"locator": cached, "playwright_code": cached, "strategy": "cache", "confidence": 1.0}]

        page_html_section = ""
        if page_html:
            page_html_section = f"PAGE HTML (first 4000 chars):\n```html\n{page_html[:4000]}\n```"

        prompt = HYBRID_HEAL_PROMPT.format(
            broken_locator=broken_locator,
            test_code=test_code[:2000],
            traceback=traceback[:1500],
            page_html_section=page_html_section,
            max_suggestions=max_suggestions,
        )

        response = self.client.messages.create(
            model=config.claude_model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:-1])
        try:
            suggestions = json.loads(text)
            for s in suggestions:
                s["source"] = "ai"
            return suggestions
        except json.JSONDecodeError:
            return []

    # ── File patching ──────────────────────────────────────────

    def patch_file(self, file_path: str, old_value: str, new_value: str) -> tuple[bool, int]:
        """
        Replace old_value with new_value in a Python file.
        Backs up the original before patching.
        Returns (success, replacements_count).
        """
        path = Path(file_path)
        if not path.exists():
            return False, 0

        content = path.read_text(encoding="utf-8")
        escaped = re.escape(old_value)
        new_content, count = re.subn(escaped, new_value, content)

        if count == 0:
            return False, 0

        # Backup
        backup = path.with_suffix(".py.bak")
        backup.write_text(content, encoding="utf-8")
        # Write patched
        path.write_text(new_content, encoding="utf-8")
        return True, count

    def patch_locators_dict(
        self,
        file_path: str,
        locator_name: str,
        new_expression: str,
    ) -> bool:
        """
        Patch a specific entry in a LOCATORS dict in a page object file.
        E.g. replace: "login_button": (AppiumBy.ID, "old_id")
              with:   "login_button": (AppiumBy.ACCESSIBILITY_ID, "new_id")
        """
        path = Path(file_path)
        if not path.exists():
            return False

        content = path.read_text(encoding="utf-8")
        # Match the line with the locator key in LOCATORS dict
        pattern = rf'(["\']){re.escape(locator_name)}\1\s*:\s*\([^)]+\)'
        replacement = f'"{locator_name}": {new_expression}'
        new_content, count = re.subn(pattern, replacement, content)

        if count == 0:
            return False

        backup = path.with_suffix(".py.bak")
        backup.write_text(content, encoding="utf-8")
        path.write_text(new_content, encoding="utf-8")
        return True

    def save_heal(self, key: str, healed_value: str):
        self.db[key] = healed_value
        self._save_db()

    # ── Full pipeline ──────────────────────────────────────────

    def heal_test_file(
        self,
        test_file: str,
        traceback: str,
        platform: str,
        app_type: str,
        driver=None,
    ) -> list[dict]:
        """
        Full healing pipeline for a failing mobile test.
        Returns list of healing actions taken.
        """
        path = Path(test_file)
        if not path.exists():
            return []

        code = path.read_text(encoding="utf-8")
        actions = []

        if app_type == "hybrid" and is_webview_locator_failure(traceback):
            # Playwright WebView healing
            locators = extract_webview_locators(traceback, code)
            page_html = ""
            if driver:
                try:
                    page_html = driver.playwright_page().content()
                except Exception:
                    pass

            for broken in locators:
                if not broken or len(broken) < 3:
                    continue
                suggestions = self.heal_webview(broken, code, traceback, page_html)
                if suggestions:
                    best = max(suggestions, key=lambda x: x.get("confidence", 0))
                    healed = best.get("locator", broken)
                    success, count = self.patch_file(test_file, broken, healed)
                    if success:
                        self.save_heal(f"webview:{broken}", healed)
                    actions.append({
                        "type": "webview",
                        "broken": broken,
                        "healed": healed,
                        "strategy": best.get("strategy", ""),
                        "confidence": best.get("confidence", 0),
                        "replacements": count,
                        "success": success,
                        "source": best.get("source", "ai"),
                    })

        elif app_type == "native" and is_native_locator_failure(traceback):
            # Appium native healing
            locators = extract_native_locators(traceback, code)
            page_source = ""
            if driver:
                try:
                    page_source = driver.driver.page_source
                except Exception:
                    pass

            for broken in locators:
                if not broken or len(broken) < 2:
                    continue
                # Guess locator type from traceback
                locator_type = "accessibility_id"
                if "resource-id" in traceback or "AppiumBy.ID" in traceback:
                    locator_type = "resource-id"
                elif "xpath" in traceback.lower():
                    locator_type = "xpath"
                elif "ios_predicate" in traceback.lower():
                    locator_type = "ios_predicate"

                suggestions = self.heal_native(
                    broken, locator_type, code, traceback, platform, page_source
                )
                if suggestions:
                    best = max(suggestions, key=lambda x: x.get("confidence", 0))
                    new_expr = best.get("full_expression", "")
                    old_expr = f'AppiumBy.{locator_type.upper()}, "{broken}"'
                    success, count = self.patch_file(test_file, old_expr, new_expr) if new_expr else (False, 0)
                    if success:
                        self.save_heal(f"native:{platform}:{locator_type}:{broken}", new_expr)
                    actions.append({
                        "type": "native",
                        "platform": platform,
                        "broken": broken,
                        "broken_type": locator_type,
                        "healed": new_expr,
                        "strategy": best.get("strategy", ""),
                        "confidence": best.get("confidence", 0),
                        "replacements": count,
                        "success": success,
                        "source": best.get("source", "ai"),
                    })

        return actions


# ─────────────────────────────────────────────────────────────
# CLI (standalone healing)
# ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="AI Mobile Locator Healer")
    parser.add_argument("--test",      required=True, help="Test file to heal")
    parser.add_argument("--traceback", required=True, help="Path to traceback text file")
    parser.add_argument("--platform",  default="android", choices=["android", "ios"])
    parser.add_argument("--app-type",  default="native",  choices=["native", "hybrid"])
    args = parser.parse_args()

    tb = Path(args.traceback).read_text()
    healer = MobileLocatorHealer()

    if RICH:
        console.rule("[bold cyan]Mobile AI Self-Healer[/bold cyan]")

    actions = healer.heal_test_file(args.test, tb, args.platform, args.app_type)

    if not actions:
        print("No healable locator failures detected.")
        return

    for a in actions:
        status = "✓" if a.get("success") else "✗"
        print(f"\n{status} [{a['type']}] {a['broken']!r}")
        if a.get("healed"):
            print(f"  → {a['healed']!r}")
        print(f"  strategy={a.get('strategy')} confidence={a.get('confidence', 0):.0%}")

    healed_count = sum(1 for a in actions if a.get("success"))
    print(f"\n{healed_count}/{len(actions)} locators healed.")


if __name__ == "__main__":
    main()
