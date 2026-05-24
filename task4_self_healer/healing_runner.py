#!/usr/bin/env python3
"""
Task 4: AI-Powered Self-Healing Test Runner
Detects locator failures at runtime, uses Claude to find alternative selectors,
patches tests on-the-fly, and generates a comprehensive healing report.

Usage:
    python healing_runner.py --tests scripts/
    python healing_runner.py --tests scripts/ --report reports/
    python healing_runner.py --tests scripts/ --max-heal-attempts 3
"""

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.syntax import Syntax
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None

try:
    from jinja2 import Template
    HAS_JINJA = True
except ImportError:
    HAS_JINJA = False


# ─────────────────────────────────────────────
# Locator Failure Detector
# ─────────────────────────────────────────────

LOCATOR_ERROR_PATTERNS = [
    r"strict mode violation",
    r"locator\.(click|fill|type|check|hover|select_option|get_attribute|inner_text|text_content|wait_for)",
    r"TimeoutError.*waiting for",
    r"Element not found",
    r"No element found for selector",
    r"waiting for selector",
    r"get_by_test_id",
    r"get_by_role.*strict mode",
    r"page\.locator\(",
    r"ElementHandle",
    r"selector.*did not match",
    r"locator.*timeout",
]

LOCATOR_EXTRACT_PATTERNS = [
    r'page\.locator\(["\']([^"\']+)["\']\)',
    r'page\.get_by_test_id\(["\']([^"\']+)["\']\)',
    r'page\.get_by_role\(["\']([^"\']+)["\'].*name=["\']([^"\']+)["\']\)',
    r'page\.get_by_text\(["\']([^"\']+)["\']\)',
    r'page\.get_by_label\(["\']([^"\']+)["\']\)',
    r'page\.get_by_placeholder\(["\']([^"\']+)["\']\)',
    r'\.locator\(["\']([^"\']+)["\']\)',
    r'#([a-zA-Z][\w-]+)',          # IDs
    r'\[data-testid=["\']([^"\']+)["\']\]',
    r'waiting for.*selector.*["\']([^"\']+)["\']',
]

def is_locator_failure(traceback: str) -> bool:
    """Determine if a test failure is due to a broken locator."""
    for pattern in LOCATOR_ERROR_PATTERNS:
        if re.search(pattern, traceback, re.IGNORECASE):
            return True
    return False

def extract_broken_locators(traceback: str, test_code: str = "") -> list[str]:
    """Extract the failing locator strings from traceback and test code."""
    locators = set()
    combined = (traceback or "") + "\n" + (test_code or "")
    for pattern in LOCATOR_EXTRACT_PATTERNS:
        for match in re.finditer(pattern, combined):
            locators.add(match.group(1))
    return list(locators)


# ─────────────────────────────────────────────
# AI Self-Healer
# ─────────────────────────────────────────────

class AILocatorHealer:
    """
    Uses Claude to:
    1. Understand what the broken locator was trying to find
    2. Suggest alternative selectors
    3. Patch the test file with healed locators
    """

    def __init__(self):
        self.healed_db_path = config.healed_locators_db
        self.healed_db = self._load_db()

    def _load_db(self) -> dict:
        try:
            with open(self.healed_db_path) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save_db(self):
        with open(self.healed_db_path, "w") as f:
            json.dump(self.healed_db, f, indent=2)

    def get_cached_heal(self, broken_locator: str) -> Optional[str]:
        """Return a previously healed locator if available."""
        return self.healed_db.get(broken_locator)

    def suggest_alternatives(
        self,
        broken_locator: str,
        test_code: str,
        traceback: str,
        page_html_snippet: str = "",
        max_suggestions: int = 5
    ) -> list[dict]:
        """Use Claude to suggest alternative locators."""

        prompt = f"""
You are a Playwright expert specialising in test resilience and self-healing.

A test is failing because this locator no longer works:
BROKEN LOCATOR: {broken_locator}

TEST CODE CONTEXT:
```python
{test_code[:2000]}
```

ERROR TRACEBACK:
```
{traceback[:2000]}
```

{f"PAGE HTML SNAPSHOT (partial):{chr(10)}```html{chr(10)}{page_html_snippet[:3000]}{chr(10)}```" if page_html_snippet else ""}

The locator may have changed because:
- The element's ID, class, or data-testid was renamed
- The element structure changed
- The text content changed
- The element was moved in the DOM

Suggest {max_suggestions} alternative Playwright locators that would find the same element.
Order from most resilient/semantic to least.

Return a JSON array:
[
  {{
    "locator": "page.get_by_role('button', name='Login')",
    "strategy": "ARIA role + name",
    "confidence": 0.95,
    "rationale": "ARIA role-based locators are most stable",
    "playwright_code": "page.get_by_role('button', name='Login')"
  }},
  ...
]

Return ONLY valid JSON. No markdown.
"""

        result = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "text"],
            capture_output=True, text=True, timeout=120
        )
        text = result.stdout.strip()
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:-1])

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return [{"locator": broken_locator, "strategy": "original", "confidence": 0.0, "rationale": "Could not parse alternatives", "playwright_code": broken_locator}]

    def patch_test_file(self, test_file: str, broken_locator: str, healed_locator: str) -> tuple[bool, int]:
        """
        Patch a test file to replace broken locator with healed one.
        Returns (success, replacements_made).
        """
        with open(test_file, "r", encoding="utf-8") as f:
            content = f.read()

        # Escape for regex
        escaped = re.escape(broken_locator)
        new_content, count = re.subn(escaped, healed_locator, content)

        if count == 0:
            return False, 0

        # Backup original
        backup_path = test_file + ".bak"
        with open(backup_path, "w", encoding="utf-8") as f:
            f.write(content)

        # Write patched
        with open(test_file, "w", encoding="utf-8") as f:
            f.write(new_content)

        # Update DB
        self.healed_db[broken_locator] = healed_locator
        self._save_db()

        return True, count

    def heal_with_ai_context(self, test_file: str, traceback: str, test_code: str) -> list[dict]:
        """
        Full healing pipeline: extract locators → get alternatives → patch file.
        Returns list of healing actions taken.
        """
        broken_locators = extract_broken_locators(traceback, test_code)
        healing_actions = []

        for broken in broken_locators:
            if not broken or len(broken) < 3:
                continue

            # Check cache first
            cached = self.get_cached_heal(broken)
            if cached:
                success, count = self.patch_test_file(test_file, broken, cached)
                healing_actions.append({
                    "broken": broken,
                    "healed": cached,
                    "source": "cache",
                    "replacements": count,
                    "success": success
                })
                continue

            # Get AI suggestions
            alternatives = self.suggest_alternatives(broken, test_code, traceback)

            if alternatives:
                best = max(alternatives, key=lambda x: x.get("confidence", 0))
                healed_locator = best.get("playwright_code", broken)

                success, count = self.patch_test_file(test_file, broken, healed_locator)
                healing_actions.append({
                    "broken": broken,
                    "healed": healed_locator,
                    "strategy": best.get("strategy", ""),
                    "confidence": best.get("confidence", 0),
                    "rationale": best.get("rationale", ""),
                    "all_alternatives": alternatives,
                    "source": "ai",
                    "replacements": count,
                    "success": success
                })

        return healing_actions


# ─────────────────────────────────────────────
# Self-Healing Runner
# ─────────────────────────────────────────────

class SelfHealingRunner:
    """
    Runs tests, detects locator failures, heals them, re-runs.
    Tracks all healing across iterations.
    """

    def __init__(self, tests_dir: str, max_attempts: int = 3, platform: str = ""):
        self.tests_dir = tests_dir
        self.max_attempts = max_attempts
        self.platform = platform
        self.healer = AILocatorHealer()
        self.all_healing_actions = []
        # Use a separate JSON path so the healer's iterative pytest invocations
        # (which use -x and stop after the first failure) do not overwrite
        # Task 3's authoritative test_results.json + test_report.html.
        prefix = f"{platform}_" if platform else ""
        self.report_path = f"reports/{prefix}healing_run.json"
        self.screenshot_dir = f"reports/{prefix}screenshots" if platform else "reports/screenshots"
        Path("reports").mkdir(exist_ok=True)
        Path(self.screenshot_dir).mkdir(exist_ok=True)

    def _run_pytest(self, test_file: str = None) -> dict:
        """Run pytest and return JSON report."""
        target = test_file or self.tests_dir
        cmd = [
            sys.executable, "-m", "pytest", target,
            "--json-report",
            f"--json-report-file={self.report_path}",
            "-v", "--tb=long",
            "--screenshot=only-on-failure",
            f"--output={self.screenshot_dir}",
            "-x"  # stop on first failure for faster healing loop
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        try:
            with open(self.report_path) as f:
                report = json.load(f)
        except FileNotFoundError:
            report = {"summary": {}, "tests": []}
        report["_returncode"] = result.returncode
        return report

    def _get_failures(self, report: dict) -> list[dict]:
        failures = []
        for test in report.get("tests", []):
            if test.get("outcome") in ("failed", "error"):
                failures.append(test)
        return failures

    def run_with_healing(self) -> dict:
        """Main self-healing loop."""
        run_history = []
        all_files = list(Path(self.tests_dir).glob("test_*.py"))

        if RICH:
            console.print(f"\n[bold]Found {len(all_files)} test files[/bold]")

        for attempt in range(1, self.max_attempts + 1):
            if RICH:
                console.rule(f"[bold]Attempt {attempt}/{self.max_attempts}[/bold]")

            report = self._run_pytest()
            failures = self._get_failures(report)
            summary = report.get("summary", {})

            run_history.append({
                "attempt": attempt,
                "passed": summary.get("passed", 0),
                "failed": summary.get("failed", 0),
                "total": summary.get("total", 0),
                "healed_this_run": []
            })

            if RICH:
                console.print(f"[green]Passed: {summary.get('passed',0)}[/green]  [red]Failed: {summary.get('failed',0)}[/red]")

            if not failures:
                if RICH:
                    console.print("\n[bold green]All tests passing![/bold green]")
                break

            # Attempt healing for each locator failure
            healed_any = False
            for test in failures:
                traceback = test.get("call", {}).get("longrepr", "")

                if not is_locator_failure(traceback):
                    if RICH:
                        console.print(f"  [yellow]Skipping non-locator failure:[/yellow] {test.get('nodeid')}")
                    continue

                # Find the test file
                nodeid = test.get("nodeid", "")
                file_path_str = nodeid.split("::")[0]
                test_file = Path(self.tests_dir) / Path(file_path_str).name
                if not test_file.exists():
                    test_file = Path(file_path_str)
                if not test_file.exists():
                    continue

                # Read test code
                with open(test_file) as f:
                    test_code = f.read()

                if RICH:
                    console.print(f"\n  [cyan]Self-healing:[/cyan] {test.get('nodeid')}")
                    console.print(f"  [dim]Locator failure detected — calling AI healer...[/dim]")

                actions = self.healer.heal_with_ai_context(str(test_file), traceback, test_code)
                self.all_healing_actions.extend(actions)
                run_history[-1]["healed_this_run"].extend(actions)

                for action in actions:
                    if action.get("success"):
                        healed_any = True
                        if RICH:
                            console.print(f"  [green]✓ Healed[/green] {action['broken'][:40]!r}")
                            console.print(f"    → {action['healed'][:60]!r}")
                            console.print(f"    Strategy: {action.get('strategy','')} | Confidence: {action.get('confidence',0):.0%}")

            if not healed_any:
                if RICH:
                    console.print("\n[yellow]No locator issues could be healed. Stopping.[/yellow]")
                break

            if attempt < self.max_attempts and RICH:
                console.print("\n[cyan]Re-running tests with healed locators...[/cyan]")

        # Final run to confirm
        final_report = self._run_pytest()
        return {
            "run_history": run_history,
            "final_report": final_report,
            "all_healing_actions": self.all_healing_actions,
            "generated_at": datetime.now().isoformat()
        }


# ─────────────────────────────────────────────
# HTML Report Generator
# ─────────────────────────────────────────────

HTML_REPORT_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>AI Self-Healing QA Report</title>
<style>
  :root {
    --bg: #0f1117; --surface: #1a1d27; --border: #2d3148;
    --text: #e2e8f0; --muted: #94a3b8; --green: #4ade80;
    --red: #f87171; --yellow: #fbbf24; --blue: #60a5fa;
    --purple: #a78bfa; --cyan: #22d3ee;
    --font: 'Segoe UI', system-ui, sans-serif;
    --mono: 'Cascadia Code', 'Fira Code', monospace;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: var(--font); font-size: 14px; line-height: 1.6; }
  header { background: var(--surface); border-bottom: 1px solid var(--border); padding: 2rem; }
  header h1 { font-size: 1.8rem; font-weight: 700; color: var(--cyan); }
  header p { color: var(--muted); margin-top: 0.25rem; }
  .badge { display: inline-block; padding: 2px 10px; border-radius: 20px; font-size: 12px; font-weight: 600; }
  .badge-green { background: #14532d; color: var(--green); }
  .badge-red { background: #450a0a; color: var(--red); }
  .badge-yellow { background: #422006; color: var(--yellow); }
  .badge-blue { background: #1e3a5f; color: var(--blue); }
  .container { max-width: 1200px; margin: 0 auto; padding: 2rem; }
  .grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; margin: 1.5rem 0; }
  .stat-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 1.25rem; text-align: center; }
  .stat-card .value { font-size: 2.5rem; font-weight: 700; }
  .stat-card .label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; margin-top: 4px; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; margin: 1rem 0; overflow: hidden; }
  .card-header { padding: 1rem 1.25rem; border-bottom: 1px solid var(--border); display: flex; align-items: center; gap: 0.75rem; font-weight: 600; }
  .card-body { padding: 1.25rem; }
  .attempt-row { display: flex; align-items: center; gap: 1.5rem; padding: 0.75rem 0; border-bottom: 1px solid var(--border); }
  .attempt-row:last-child { border-bottom: none; }
  .progress-bar { flex: 1; height: 8px; background: #2d3148; border-radius: 4px; overflow: hidden; }
  .progress-fill { height: 100%; border-radius: 4px; background: var(--green); transition: width 0.3s; }
  .heal-item { background: #0d1a0d; border: 1px solid #1a3a1a; border-radius: 8px; padding: 1rem; margin: 0.75rem 0; }
  .heal-locator { font-family: var(--mono); font-size: 12px; }
  .heal-broken { color: var(--red); }
  .heal-arrow { color: var(--muted); padding: 4px 0; }
  .heal-healed { color: var(--green); }
  .heal-meta { color: var(--muted); font-size: 11px; margin-top: 6px; display: flex; gap: 1rem; }
  .alternatives { margin-top: 0.75rem; }
  .alt-item { font-family: var(--mono); font-size: 11px; color: var(--muted); padding: 3px 0; }
  table { width: 100%; border-collapse: collapse; }
  th { text-align: left; padding: 0.5rem 1rem; color: var(--muted); font-size: 12px; text-transform: uppercase; border-bottom: 1px solid var(--border); }
  td { padding: 0.75rem 1rem; border-bottom: 1px solid var(--border); }
  tr:last-child td { border-bottom: none; }
  .test-passed td:first-child { border-left: 3px solid var(--green); }
  .test-failed td:first-child { border-left: 3px solid var(--red); }
  .test-healed td:first-child { border-left: 3px solid var(--yellow); }
  footer { text-align: center; padding: 2rem; color: var(--muted); font-size: 12px; border-top: 1px solid var(--border); margin-top: 2rem; }
</style>
</head>
<body>
<header>
  <div class="container">
    <h1>AI Self-Healing QA Report</h1>
    <p>Generated {{ generated_at }} &nbsp;|&nbsp; {{ total_attempts }} healing attempts &nbsp;|&nbsp; {{ total_healed }} locators auto-healed</p>
  </div>
</header>

<div class="container">
  <div class="grid-4">
    <div class="stat-card">
      <div class="value" style="color:var(--green)">{{ final_passed }}</div>
      <div class="label">Tests Passed</div>
    </div>
    <div class="stat-card">
      <div class="value" style="color:var(--red)">{{ final_failed }}</div>
      <div class="label">Tests Failed</div>
    </div>
    <div class="stat-card">
      <div class="value" style="color:var(--yellow)">{{ total_healed }}</div>
      <div class="label">Locators Healed</div>
    </div>
    <div class="stat-card">
      <div class="value" style="color:var(--cyan)">{{ success_rate }}%</div>
      <div class="label">Pass Rate</div>
    </div>
  </div>

  <div class="card">
    <div class="card-header">Healing Iterations</div>
    <div class="card-body">
      {% for run in run_history %}
      <div class="attempt-row">
        <span style="color:var(--muted); min-width:70px">Attempt {{ run.attempt }}</span>
        <div class="progress-bar">
          <div class="progress-fill" style="width:{{ (run.passed / run.total * 100) if run.total else 0 }}%"></div>
        </div>
        <span style="color:var(--green); min-width:40px">{{ run.passed }} ✓</span>
        <span style="color:var(--red); min-width:40px">{{ run.failed }} ✗</span>
        <span style="color:var(--yellow); min-width:70px">{{ run.healed_this_run|length }} healed</span>
      </div>
      {% endfor %}
    </div>
  </div>

  {% if all_healing_actions %}
  <div class="card">
    <div class="card-header">Auto-Healed Locators</div>
    <div class="card-body">
      {% for action in all_healing_actions %}
      {% if action.success %}
      <div class="heal-item">
        <div class="heal-locator heal-broken">✗ {{ action.broken }}</div>
        <div class="heal-arrow">↓ Healed via AI ({{ action.get('strategy','') }} · {{ '{:.0%}'.format(action.get('confidence', 0)) }} confidence)</div>
        <div class="heal-locator heal-healed">✓ {{ action.healed }}</div>
        <div class="heal-meta">
          <span>Source: {{ action.source }}</span>
          <span>Replacements: {{ action.replacements }}</span>
          {% if action.rationale %}<span>{{ action.rationale }}</span>{% endif %}
        </div>
        {% if action.get('all_alternatives') and action.all_alternatives|length > 1 %}
        <div class="alternatives">
          <div style="font-size:11px; color:var(--muted); margin-top:6px;">Other alternatives considered:</div>
          {% for alt in action.all_alternatives[1:4] %}
          <div class="alt-item">{{ loop.index+1 }}. {{ alt.playwright_code }} ({{ '{:.0%}'.format(alt.get('confidence',0)) }})</div>
          {% endfor %}
        </div>
        {% endif %}
      </div>
      {% endif %}
      {% endfor %}
    </div>
  </div>
  {% endif %}

  <div class="card">
    <div class="card-header">Final Test Results</div>
    <div class="card-body" style="padding:0">
      <table>
        <thead>
          <tr><th>Test</th><th>Outcome</th><th>Duration</th><th>Healed</th></tr>
        </thead>
        <tbody>
          {% for test in final_tests %}
          <tr class="test-{{ test.css_class }}">
            <td style="font-family:var(--mono); font-size:12px">{{ test.nodeid }}</td>
            <td><span class="badge badge-{{ test.badge_class }}">{{ test.outcome }}</span></td>
            <td style="color:var(--muted)">{{ '{:.2f}s'.format(test.duration) }}</td>
            <td>{{ '✓ healed' if test.healed else '' }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>
</div>

<footer>
  AI Self-Healing QA Framework &nbsp;|&nbsp; Powered by Claude + Playwright &nbsp;|&nbsp; {{ generated_at }}
</footer>
</body>
</html>
"""


def generate_html_report(result: dict, output_path: str):
    """Generate an HTML report from healing results."""
    run_history = result.get("run_history", [])
    final_report = result.get("final_report", {})
    all_healing_actions = result.get("all_healing_actions", [])
    generated_at = result.get("generated_at", datetime.now().isoformat())

    # Build final tests list
    healed_ids = {a.get("broken", "") for a in all_healing_actions if a.get("success")}
    final_tests = []
    for test in final_report.get("tests", []):
        outcome = test.get("outcome", "unknown")
        traceback = test.get("call", {}).get("longrepr", "")
        was_healed = any(h in traceback or h in test.get("nodeid", "") for h in healed_ids) if healed_ids else False

        css = {"passed": "passed", "failed": "failed"}.get(outcome, "failed")
        badge = {"passed": "green", "failed": "red"}.get(outcome, "yellow")
        final_tests.append({
            "nodeid": test.get("nodeid", ""),
            "outcome": outcome,
            "duration": test.get("duration", 0),
            "healed": was_healed,
            "css_class": css,
            "badge_class": badge
        })

    summary = final_report.get("summary", {})
    passed = summary.get("passed", 0)
    total = summary.get("total", 1)

    context = {
        "generated_at": generated_at[:19].replace("T", " "),
        "total_attempts": len(run_history),
        "total_healed": sum(1 for a in all_healing_actions if a.get("success")),
        "final_passed": passed,
        "final_failed": summary.get("failed", 0),
        "success_rate": round(passed / total * 100) if total else 0,
        "run_history": run_history,
        "all_healing_actions": all_healing_actions,
        "final_tests": final_tests
    }

    if HAS_JINJA:
        template = Template(HTML_REPORT_TEMPLATE)
        html = template.render(**context)
    else:
        # Minimal fallback without jinja2
        html = f"<html><body><h1>Self-Healing Report</h1><pre>{json.dumps(context, indent=2)}</pre></body></html>"

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)


# ─────────────────────────────────────────────
# Main CLI
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Self-healing Playwright test runner with AI locator repair"
    )
    parser.add_argument("--tests", required=True, help="Path to test scripts directory")
    parser.add_argument("--report", default="reports", help="Output directory for HTML report")
    parser.add_argument("--max-heal-attempts", type=int, default=3, help="Max healing iterations")
    parser.add_argument("--clear-heal-cache", action="store_true", help="Clear the healed locators cache")
    parser.add_argument("--platform", default="", choices=["", "ios", "android", "web"],
                        help="Prefix report filenames with this platform (e.g. ios_healing_run.json)")
    args = parser.parse_args()

    if RICH:
        console.rule("[bold cyan]Task 4: Self-Healing Test Runner[/bold cyan]")
        console.print(f"[dim]Tests: {args.tests} | Max attempts: {args.max_heal_attempts}[/dim]\n")

    if args.clear_heal_cache and Path(config.healed_locators_db).exists():
        os.remove(config.healed_locators_db)
        if RICH:
            console.print("[yellow]Healed locators cache cleared[/yellow]\n")

    runner = SelfHealingRunner(args.tests, args.max_heal_attempts, platform=args.platform)
    result = runner.run_with_healing()

    # Generate report
    prefix = f"{args.platform}_" if args.platform else ""
    report_path = os.path.join(args.report, f"{prefix}self_healing_report.html")
    generate_html_report(result, report_path)

    # Save raw JSON
    json_path = os.path.join(args.report, f"{prefix}self_healing_result.json")
    Path(args.report).mkdir(exist_ok=True)
    with open(json_path, "w") as f:
        json.dump(result, f, indent=2, default=str)

    # Print summary
    if RICH:
        console.rule("[bold]Final Summary[/bold]")
        final_summary = result.get("final_report", {}).get("summary", {})
        healed_count = sum(1 for a in result.get("all_healing_actions", []) if a.get("success"))

        console.print(f"[green]Passed:[/green] {final_summary.get('passed',0)}")
        console.print(f"[red]Failed:[/red] {final_summary.get('failed',0)}")
        console.print(f"[yellow]Locators auto-healed:[/yellow] {healed_count}")
        console.print(f"\n[bold green]✓ HTML Report:[/bold green] {report_path}")
        console.print(f"[dim]JSON results:[/dim] {json_path}")
        console.print(f"[dim]Healed locators DB:[/dim] {config.healed_locators_db}\n")
    else:
        print(f"\n✓ Report: {report_path}")


if __name__ == "__main__":
    main()
