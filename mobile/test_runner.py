"""
mobile/test_runner.py
Runs mobile tests (Appium native + hybrid) with AI failure analysis
and auto-logs bugs to Jira via MCP — integrates with Task 3 JiraBugLogger.

Usage:
    python mobile/test_runner.py --tests mobile/scripts/ --platform android --app-type native
    python mobile/test_runner.py --tests mobile/scripts/ --platform ios     --app-type hybrid --heal
    python mobile/test_runner.py --tests mobile/scripts/ --platform android --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config

# Reuse Task 3 analyser and bug logger
sys.path.insert(0, str(Path(__file__).parent.parent / "task3_bug_logger"))
from test_runner_with_logging import AIFailureAnalyser, JiraBugLogger

from mobile.self_healer import (
    MobileLocatorHealer,
    is_native_locator_failure,
    is_webview_locator_failure,
)

try:
    from rich.console import Console
    from rich.table import Table
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


# ─────────────────────────────────────────────────────────────
# Mobile test runner
# ─────────────────────────────────────────────────────────────

class MobileTestRunner:
    """
    Runs pytest for Appium mobile tests and collects structured results.
    Configures Appium environment variables before running.
    """

    def __init__(self, tests_dir: str, platform: str, app_type: str):
        self.tests_dir = tests_dir
        self.platform  = platform
    def __init__(self, tests_dir: str, platform: str, app_type: str):
        self.tests_dir = tests_dir
        self.platform  = platform
        self.app_type  = app_type
        self.report_path = Path(config.reports_dir) / f"mobile_{platform}_{app_type}_results.json"
        self.report_path.parent.mkdir(parents=True, exist_ok=True)

    def _env(self) -> dict:
        """Build environment with mobile-specific vars."""
        env = os.environ.copy()
        env["MOBILE_PLATFORM"] = self.platform
        env["MOBILE_APP_TYPE"] = self.app_type
        return env

    def run(self, markers: str = None) -> dict:
        """Run tests and return JSON report dict."""
        marker_filter = ["-m", f"{self.platform} and {self.app_type}"]
        if markers:
            marker_filter = ["-m", markers]

        cmd = [
            sys.executable, "-m", "pytest",
            self.tests_dir,
            "--json-report",
            f"--json-report-file={self.report_path}",
            "-v", "--tb=long",
            "--confcutdir=mobile",
            "--rootdir=.",
        ] + marker_filter

        if RICH:
            console.print(f"[cyan]Running:[/cyan] {' '.join(cmd)}")

        result = subprocess.run(cmd, capture_output=True, text=True, env=self._env())

        try:
            report = json.loads(self.report_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            report = {
                "summary": {"passed": 0, "failed": 0, "error": 0, "total": 0},
                "tests": [],
            }

        report["_stdout"]     = result.stdout
        report["_stderr"]     = result.stderr
        report["_returncode"] = result.returncode
        report["_platform"]   = self.platform
        report["_app_type"]   = self.app_type
        return report

    def get_failures(self, report: dict) -> list[dict]:
        failures = []
        for test in report.get("tests", []):
            if test.get("outcome") in ("failed", "error"):
                failures.append({
                    "test_id":   test.get("nodeid", ""),
                    "test_name": test.get("nodeid", "").split("::")[-1],
                    "outcome":   test.get("outcome", ""),
                    "duration":  test.get("duration", 0),
                    "traceback": test.get("call", {}).get("longrepr", ""),
                    "stdout":    test.get("call", {}).get("stdout", ""),
                    "stderr":    test.get("call", {}).get("stderr", ""),
                    "keywords":  list(test.get("keywords", {}).keys()),
                    "file":      test.get("nodeid", "").split("::")[0],
                    "platform":  self.platform,
                    "app_type":  self.app_type,
                })
        return failures


# ─────────────────────────────────────────────────────────────
# Enhanced failure analyser (mobile-aware)
# ─────────────────────────────────────────────────────────────

class MobileFailureAnalyser(AIFailureAnalyser):
    """
    Extends the web failure analyser with mobile-specific root cause categories.
    Inherits analyse_failure() but enriches the prompt context.
    """

    MOBILE_PROMPT_SUFFIX = """
MOBILE CONTEXT:
  Platform: {platform}
  App Type: {app_type}

Additional root_cause_category values for mobile:
  APPIUM_LOCATOR_CHANGE  — element accessibility id / resource-id / predicate changed
  WEBVIEW_LOCATOR_CHANGE — hybrid app WebView CSS/data-testid changed
  APP_CRASH              — application crashed (fatal exception in logs)
  PERMISSION_DIALOG      — OS permission dialog blocked the test
  KEYBOARD_ISSUE         — soft keyboard interference
  DEEP_LINK_FAILURE      — URL scheme / intent resolution failed
  NETWORK_CONDITION      — throttled/offline network in test
  DEVICE_NOT_READY       — emulator/real device disconnected
  CONTEXT_SWITCH_FAILURE — could not switch to WebView context (hybrid)
"""

    def analyse_mobile_failure(self, failure: dict) -> dict:
        """Analyse a mobile test failure with platform context."""
        # Inject mobile context into the base analyser's prompt by enriching the failure
        platform = failure.get("platform", "unknown")
        app_type = failure.get("app_type", "native")

        # We piggyback on the base analyse_failure by adding platform info to stdout
        enriched = dict(failure)
        enriched["stdout"] = (
            f"[Mobile Context]\nPlatform: {platform}\nApp Type: {app_type}\n\n"
            + enriched.get("stdout", "")
        )
        enriched["stderr"] = (
            self.MOBILE_PROMPT_SUFFIX.format(platform=platform, app_type=app_type)
            + "\n"
            + enriched.get("stderr", "")
        )
        return self.analyse_failure(enriched)


# ─────────────────────────────────────────────────────────────
# Self-healing runner (mobile)
# ─────────────────────────────────────────────────────────────

class MobileSelfHealingRunner:
    """
    Run → detect locator failures → AI heal → rerun → report.
    Works for both native Appium and hybrid WebView locators.
    """

    def __init__(self, tests_dir: str, platform: str, app_type: str, max_attempts: int = 3):
        self.runner       = MobileTestRunner(tests_dir, platform, app_type)
        self.healer       = MobileLocatorHealer()
        self.platform     = platform
        self.app_type     = app_type
        self.max_attempts = max_attempts
        self.all_actions  = []

    def run(self) -> dict:
        run_history = []

        for attempt in range(1, self.max_attempts + 1):
            if RICH:
                console.rule(f"[bold]Mobile Attempt {attempt}/{self.max_attempts}[/bold]")

            report   = self.runner.run()
            failures = self.runner.get_failures(report)
            summary  = report.get("summary", {})

            run_history.append({
                "attempt":          attempt,
                "passed":           summary.get("passed", 0),
                "failed":           summary.get("failed", 0),
                "total":            summary.get("total", 0),
                "healed_this_run":  [],
            })

            if RICH:
                console.print(f"[green]✓ {summary.get('passed',0)}[/green]  [red]✗ {summary.get('failed',0)}[/red]")

            if not failures:
                break

            healed_any = False
            for f in failures:
                tb   = f.get("traceback", "")
                file = f.get("file", "")

                is_native  = is_native_locator_failure(tb)
                is_webview = is_webview_locator_failure(tb)

                if not (is_native or is_webview):
                    if RICH:
                        console.print(f"  [yellow]Non-locator failure:[/yellow] {f['test_name']} — skip heal")
                    continue

                test_file = Path(self.runner.tests_dir) / Path(file).name
                if not test_file.exists():
                    test_file = Path(file)
                if not test_file.exists():
                    continue

                if RICH:
                    kind = "native" if is_native else "webview"
                    console.print(f"\n  [cyan]Healing {kind} locator failure:[/cyan] {f['test_name']}")

                actions = self.healer.heal_test_file(
                    str(test_file), tb, self.platform, self.app_type
                )
                self.all_actions.extend(actions)
                run_history[-1]["healed_this_run"].extend(actions)

                for a in actions:
                    if a.get("success"):
                        healed_any = True
                        if RICH:
                            console.print(f"  [green]✓ Healed[/green] {a.get('broken','')[:50]!r}")
                            console.print(f"    → {a.get('healed','')[:60]!r} ({a.get('confidence',0):.0%})")

            if not healed_any:
                if RICH:
                    console.print("[yellow]No locators healed — stopping.[/yellow]")
                break

        final_report = self.runner.run()
        return {
            "run_history":       run_history,
            "final_report":      final_report,
            "all_healing_actions": self.all_actions,
            "platform":          self.platform,
            "app_type":          self.app_type,
            "generated_at":      datetime.now().isoformat(),
        }


# ─────────────────────────────────────────────────────────────
# Main CLI
# ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Mobile test runner with AI healing + Jira bug logging")
    parser.add_argument("--tests",        required=True,    help="Path to mobile test scripts directory")
    parser.add_argument("--platform",     default="android", choices=["android", "ios"])
    parser.add_argument("--app-type",     default="native",  choices=["native", "hybrid"])
    parser.add_argument("--project",      default=config.jira_project_key)
    parser.add_argument("--markers",      help="pytest markers filter")
    parser.add_argument("--dry-run",      action="store_true", help="Analyse but don't log to Jira")
    parser.add_argument("--heal",         action="store_true", help="Enable self-healing")
    parser.add_argument("--max-attempts", type=int, default=3)
    args = parser.parse_args()

    if RICH:
        console.rule(f"[bold cyan]Mobile Test Runner — {args.platform.title()} {args.app_type.title()}[/bold cyan]")

    if args.heal:
        healing_runner = MobileSelfHealingRunner(
            args.tests, args.platform, args.app_type, args.max_attempts
        )
        result = healing_runner.run()
        failures = healing_runner.runner.get_failures(result["final_report"])
        report   = result["final_report"]
        if RICH:
            healed = sum(1 for a in result["all_healing_actions"] if a.get("success"))
            console.print(f"\n[yellow]Locators auto-healed: {healed}[/yellow]")
    else:
        runner   = MobileTestRunner(args.tests, args.platform, args.app_type)
        report   = runner.run(args.markers)
        failures = runner.get_failures(report)

    # Analyse + log failures to Jira
    analyser  = MobileFailureAnalyser()
    logger    = JiraBugLogger(args.project)

    if not failures:
        if RICH:
            console.print("[bold green]All mobile tests passed![/bold green]")
        return

    if RICH:
        console.print(f"\n[bold]Analysing {len(failures)} failures...[/bold]")

    for f in failures:
        if RICH:
            console.print(f"\n  [red]{f['test_name']}[/red] [{f['platform']} / {f['app_type']}]")

        analysis = analyser.analyse_mobile_failure(f)

        if RICH:
            console.print(f"  Root cause: [yellow]{analysis.get('root_cause_category')}[/yellow]")
            console.print(f"  Summary:    {analysis.get('summary')}")

        result = logger.log_bug(analysis, f, dry_run=args.dry_run)

        if RICH:
            if result.get("dry_run"):
                console.print("  [dim](dry-run) would log bug[/dim]")
            elif result.get("success"):
                console.print(f"  [green]✓ Logged → {result['issue_key']}[/green]")
            else:
                console.print(f"  [red]✗ Log failed: {result.get('error')}[/red]")

    # Summary
    summary = report.get("summary", {})
    if RICH:
        console.rule("[bold]Mobile Summary[/bold]")
        console.print(f"[green]Passed:[/green] {summary.get('passed', 0)}")
        console.print(f"[red]Failed:[/red] {summary.get('failed', 0)}")
        console.print(f"Platform: {args.platform} | App type: {args.app_type}")


if __name__ == "__main__":
    main()
