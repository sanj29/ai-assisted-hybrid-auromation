#!/usr/bin/env python3
"""
Task 3: AI-Powered Test Runner with Auto Bug Logging
Runs Playwright tests, uses Claude to analyse failures, and logs bugs to Jira via MCP.

Usage:
    python test_runner_with_logging.py --tests scripts/
    python test_runner_with_logging.py --tests scripts/ --project PROJ
    python test_runner_with_logging.py --tests scripts/ --dry-run
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import config
import requests


def _run_claude(prompt: str) -> str:
    """Run a prompt through the local Claude Code CLI and return the output."""
    result = subprocess.run(
        ["claude", "-p", prompt, "--output-format", "text"],
        capture_output=True, text=True, timeout=120
    )
    if result.returncode != 0:
        raise RuntimeError(f"claude CLI error: {result.stderr[:500]}")
    return result.stdout.strip()

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich import print as rprint
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


# ─────────────────────────────────────────────
# Test Runner
# ─────────────────────────────────────────────

class PlaywrightTestRunner:
    """Runs pytest with Playwright and collects results."""

    def __init__(self, tests_dir: str, platform: str = ""):
        self.tests_dir = tests_dir
        self.platform = platform
        prefix = f"{platform}_" if platform else ""
        self.report_path = f"reports/{prefix}test_results.json"
        self.html_path = f"reports/{prefix}test_report.html"
        self.screenshot_dir = f"reports/{prefix}screenshots" if platform else "reports/screenshots"
        self.log_path = f"reports/{prefix}test_run.log"
        Path("reports").mkdir(exist_ok=True)

    def run(self, markers: str = None) -> dict:
        """Run tests and return results dict.

        Streams pytest output line-by-line to the terminal AND to
        reports/<platform>_test_run.log so users can watch per-test progress
        live instead of waiting for the whole run to finish.
        """
        cmd = [
            sys.executable, "-u", "-m", "pytest",
            self.tests_dir,
            "--json-report",
            f"--json-report-file={self.report_path}",
            f"--html={self.html_path}",
            "--self-contained-html",
            "-v", "--tb=long",
            "--screenshot=only-on-failure",
            f"--output={self.screenshot_dir}",
        ]
        if markers:
            cmd.extend(["-m", markers])

        if RICH:
            console.print(f"[cyan]Running:[/cyan] {' '.join(cmd)}")
            console.print(f"[dim]Streaming output to {self.log_path}[/dim]\n")
        else:
            print(f"Running: {' '.join(cmd)}")
            print(f"Streaming output to {self.log_path}")

        # Always run pytest from the project root so paths like `scripts/ios`,
        # `pages/`, and `conftest.py` resolve correctly.
        project_root = Path(__file__).resolve().parent.parent

        # Force unbuffered output on the child so we can stream line-by-line.
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}

        captured: list[str] = []
        header = (
            f"=== pytest run started {datetime.now().isoformat(timespec='seconds')} ===\n"
            f"=== cmd: {' '.join(cmd)} ===\n"
        )
        with open(self.log_path, "w", encoding="utf-8") as log_f:
            log_f.write(header)
            log_f.flush()

            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,  # merge so failure tracebacks appear in order
                text=True,
                bufsize=1,                  # line-buffered
                cwd=project_root,
                env=env,
            )

            assert proc.stdout is not None
            for line in proc.stdout:
                # Echo live to the console (raw write to avoid Rich markup escaping pytest output)
                sys.stdout.write(line)
                sys.stdout.flush()
                log_f.write(line)
                captured.append(line)

            returncode = proc.wait()
            footer = f"=== pytest exited {returncode} at {datetime.now().isoformat(timespec='seconds')} ===\n"
            log_f.write(footer)

        stdout_text = "".join(captured)

        # Load JSON report. Catch corruption too — pytest-json-report has been
        # observed to emit malformed JSON when many tests fail with huge
        # tracebacks. We'd rather keep the streamed log + returncode than crash.
        report = None
        json_parse_error = None
        try:
            with open(self.report_path) as f:
                report = json.load(f)
        except FileNotFoundError:
            pass
        except json.JSONDecodeError as e:
            json_parse_error = f"{e.__class__.__name__}: {e}"
            print(
                f"warning: could not parse {self.report_path} as JSON "
                f"({json_parse_error}). See {self.log_path} for raw output.",
                file=sys.stderr,
            )

        if report is None:
            report = {
                "summary": {"passed": 0, "failed": 0, "error": 0, "total": 0},
                "tests": [],
            }

        report["_stdout"] = stdout_text
        report["_stderr"] = ""  # merged into stdout above
        report["_returncode"] = returncode
        report["_log_path"] = self.log_path
        if json_parse_error:
            report["_json_parse_error"] = json_parse_error
        return report

    def get_failures(self, report: dict) -> list[dict]:
        """Extract failed test details from report."""
        failures = []
        for test in report.get("tests", []):
            if test.get("outcome") in ("failed", "error"):
                failures.append({
                    "test_id": test.get("nodeid", ""),
                    "test_name": test.get("nodeid", "").split("::")[-1],
                    "outcome": test.get("outcome", ""),
                    "duration": test.get("duration", 0),
                    "traceback": test.get("call", {}).get("longrepr", ""),
                    "stdout": test.get("call", {}).get("stdout", ""),
                    "stderr": test.get("call", {}).get("stderr", ""),
                    "screenshot": test.get("call", {}).get("screenshot", ""),
                    "keywords": list(test.get("keywords", {}).keys()) if isinstance(test.get("keywords"), dict) else list(test.get("keywords") or []),
                    "file": test.get("nodeid", "").split("::")[0],
                })
        return failures


# ─────────────────────────────────────────────
# AI Failure Analyser
# ─────────────────────────────────────────────

class AIFailureAnalyser:
    """Uses local Claude CLI to analyse test failures and generate bug reports."""

    def __init__(self):
        pass

    def analyse_failure(self, failure: dict) -> dict:
        """Analyse a single test failure and return structured bug report."""

        prompt = f"""
You are a senior QA engineer analysing an automated test failure.

=== TEST FAILURE ===
Test ID: {failure['test_id']}
Test Name: {failure['test_name']}
Outcome: {failure['outcome']}
Duration: {failure['duration']:.2f}s
File: {failure['file']}
Tags/Markers: {', '.join(failure['keywords'])}

TRACEBACK:
{failure['traceback'][:3000]}

STDOUT:
{failure['stdout'][:1000]}

STDERR:
{failure['stderr'][:500]}
=== END ===

Analyse this failure and return a JSON object with:
{{
  "root_cause_category": "one of: UI_LOCATOR_CHANGE | API_ERROR | DATA_ISSUE | TIMING_ISSUE | ENVIRONMENT_ISSUE | ASSERTION_FAILURE | APPLICATION_BUG | TEST_CODE_BUG",
  "severity": "Critical | High | Medium | Low",
  "priority": "Highest | High | Medium | Low | Lowest",
  "summary": "clear one-line bug summary (max 80 chars)",
  "description": "detailed description of what failed and why",
  "steps_to_reproduce": ["step 1", "step 2", ...],
  "expected_behaviour": "what should have happened",
  "actual_behaviour": "what actually happened",
  "environment": "test environment details",
  "possible_fix": "suggested fix or investigation path",
  "is_locator_issue": true/false,
  "affected_locators": ["any CSS/xpath selectors that appear broken"],
  "labels": ["automation", "playwright", relevant tags...],
  "components": ["component names inferred from the test"]
}}

Return ONLY valid JSON. No markdown.
"""

        text = _run_claude(prompt)
        if text.startswith("```"):
            text = "\n".join(text.split("\n")[1:-1])

        try:
            analysis = json.loads(text)
        except json.JSONDecodeError:
            analysis = {
                "root_cause_category": "UNKNOWN",
                "severity": "High",
                "priority": "High",
                "summary": f"Automated test failed: {failure['test_name'][:60]}",
                "description": f"Test failure could not be fully analysed.\n\nTraceback:\n{failure['traceback'][:1000]}",
                "steps_to_reproduce": ["Run the automated test suite"],
                "expected_behaviour": "Test should pass",
                "actual_behaviour": "Test failed",
                "environment": "CI/CD",
                "possible_fix": "Manual investigation required",
                "is_locator_issue": False,
                "affected_locators": [],
                "labels": ["automation", "test-failure"],
                "components": []
            }

        analysis["_failure"] = failure
        return analysis


# ─────────────────────────────────────────────
# Jira Bug Logger (via MCP)
# ─────────────────────────────────────────────

class JiraBugLogger:
    """Logs bugs to Jira directly via REST API (no Anthropic key needed)."""

    def __init__(self, project_key: str):
        self.project_key = project_key
        auth = base64.b64encode(f"{config.jira_email}:{config.jira_api_token}".encode()).decode()
        self.headers = {
            "Authorization": f"Basic {auth}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        cloud_id = self._resolve_cloud_id(auth)
        self.base_url = f"https://api.atlassian.com/ex/jira/{cloud_id}"

    def _resolve_cloud_id(self, auth: str) -> str:
        headers = {"Authorization": f"Basic {auth}", "Accept": "application/json"}
        site = config.jira_url.rstrip("/")
        resp = requests.get(f"{site}/rest/api/3/serverInfo", headers=headers, timeout=10)
        if resp.ok:
            base = resp.json().get("baseUrl", "")
            m = re.search(r'/ex/jira/([a-f0-9-]{36})', base)
            if m:
                return m.group(1)
        return "257844c3-bda4-4210-8b73-504712462e36"

    @staticmethod
    def _summary_prefix(test_id: str) -> str:
        """
        Build a deterministic, JQL-safe summary prefix from the test node id, e.g.
        '...::test_user_registration_screen_tc_scrum_1_001_successful_registration'
        → 'AUTO tc-scrum-1-001'
        Used both when creating the bug summary and when searching for it.
        No brackets or special chars so JQL ~ search works without escaping.
        """
        name = test_id.split("::")[-1]
        m = re.search(r"tc_scrum_(\d+)_(\d+)", name, re.IGNORECASE)
        if m:
            return f"AUTO tc-scrum-{m.group(1)}-{m.group(2)}"
        sanitized = re.sub(r"[^a-z0-9]+", "-", name.lower())[:40].strip("-")
        return f"AUTO {sanitized}"

    def find_existing_open_bug(self, test_id: str) -> dict | None:
        """
        Search by summary prefix — deterministic across runs — for an open bug.
        Uses GET /rest/api/3/search/jql (Jira Cloud current endpoint).
        Returns the first matching issue dict, or None.
        """
        prefix = self._summary_prefix(test_id)
        jql = (
            f'project = "{self.project_key}" '
            f'AND issuetype = Bug '
            f'AND summary ~ "{prefix}" '
            f'AND status NOT IN (Done, Closed, Resolved) '
            f'ORDER BY created DESC'
        )
        try:
            resp = requests.get(
                f"{self.base_url}/rest/api/3/search/jql",
                headers=self.headers,
                params={"jql": jql, "maxResults": 1,
                        "fields": "summary,status,key"},
                timeout=15,
            )
            resp.raise_for_status()
            issues = resp.json().get("issues", [])
            return issues[0] if issues else None
        except Exception:
            return None

    def _add_comment(self, issue_key: str, test_name: str, failure: dict, analysis: dict) -> dict:
        """Add a re-run comment to an existing open bug."""
        traceback = failure.get("traceback", "")[:2000]
        comment_text = (
            f"*Re-run failure detected — {datetime.now().strftime('%Y-%m-%d %H:%M')}*\n\n"
            f"Test: {test_name}\n"
            f"Root Cause: {analysis.get('root_cause_category', 'Unknown')}\n"
            f"Summary: {analysis.get('summary', '')}\n\n"
            f"*Actual behaviour:* {analysis.get('actual_behaviour', '')}\n\n"
            f"*Traceback:*\n{traceback}\n\n"
            f"_This bug is still open and was detected again by the AI QA Bot._"
        )
        payload = {
            "body": {
                "type": "doc",
                "version": 1,
                "content": [{"type": "paragraph", "content": [{"type": "text", "text": comment_text}]}]
            }
        }
        try:
            resp = requests.post(
                f"{self.base_url}/rest/api/3/issue/{issue_key}/comment",
                headers=self.headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            return {"success": True, "commented": True, "issue_key": issue_key,
                    "summary": analysis.get("summary"),
                    "jira_url": f"{self.base_url}/browse/{issue_key}"}
        except Exception as e:
            return {"success": False, "error": str(e), "summary": analysis.get("summary")}

    def log_bug(self, analysis: dict, failure: dict, dry_run: bool = False) -> dict:
        """
        Create a new Jira bug, or comment on an existing open one if already logged.
        """
        test_id = failure.get("test_id", "")
        test_name = failure.get("test_name", "")
        file_name = failure.get("file", "")
        m = re.search(r"test_([a-z]+)_(\d+)", file_name)
        related_story = f"{m.group(1).upper()}-{m.group(2)}" if m else ""

        prefix  = self._summary_prefix(test_id)
        summary = f"[AUTO] {prefix}: {analysis.get('summary', 'Automated test failure')}"
        description_text = (
            f"*Bug Summary*\n{analysis.get('description', '')}\n\n"
            f"*Root Cause:* {analysis.get('root_cause_category', 'Unknown')}\n\n"
            f"*Steps to Reproduce*\n"
            + "\n".join(f"{i+1}. {s}" for i, s in enumerate(analysis.get('steps_to_reproduce', [])))
            + f"\n\n*Expected:* {analysis.get('expected_behaviour', '')}"
            f"\n*Actual:* {analysis.get('actual_behaviour', '')}"
            f"\n\n*Test ID:* {test_id} | *File:* {file_name} | *Related:* {related_story or 'N/A'}"
            f"\n\n*Traceback:*\n{failure.get('traceback', '')[:2000]}"
            f"\n\n_Auto-logged by AI QA Bot on {datetime.now().strftime('%Y-%m-%d %H:%M')}_"
        )

        labels = list(set(analysis.get("labels", []) + ["automation"]))

        if dry_run:
            existing = self.find_existing_open_bug(test_id)
            action = f"comment on {existing['key']}" if existing else "create new"
            return {
                "dry_run": True,
                "would_create": {
                    "action": action,
                    "project": self.project_key,
                    "summary": summary,
                    "severity": analysis.get("severity"),
                    "related_story": related_story,
                }
            }

        # Check for existing open bug before creating a new one
        existing = self.find_existing_open_bug(test_id)
        if existing:
            existing_key = existing["key"]
            existing_status = existing.get("fields", {}).get("status", {}).get("name", "?")
            if RICH:
                console.print(f"[yellow]  ↳ Open bug found: {existing_key} ({existing_status}) — adding comment[/yellow]")
            return self._add_comment(existing_key, test_name, failure, analysis)

        # No existing bug — create a new one
        payload = {
            "fields": {
                "project": {"key": self.project_key},
                "summary": summary,
                "description": {
                    "type": "doc",
                    "version": 1,
                    "content": [{"type": "paragraph", "content": [{"type": "text", "text": description_text}]}]
                },
                "issuetype": {"name": "Bug"},
                "priority": {"name": analysis.get("priority", "High")},
                "labels": labels,
            }
        }

        try:
            resp = requests.post(
                f"{self.base_url}/rest/api/3/issue",
                headers=self.headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            issue_key = resp.json().get("key", "CREATED")
            return {
                "success": True,
                "commented": False,
                "issue_key": issue_key,
                "summary": analysis.get("summary"),
                "jira_url": f"{self.base_url}/browse/{issue_key}",
            }
        except Exception as e:
            return {"success": False, "error": str(e), "summary": analysis.get("summary")}


# ─────────────────────────────────────────────
# Reporting
# ─────────────────────────────────────────────

def print_run_summary(report: dict, failures: list, bug_results: list):
    summary = report.get("summary", {})
    if RICH:
        console.rule("[bold]Test Run Summary[/bold]")
        table = Table(show_header=True)
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="bold")

        total = summary.get("total", 0)
        passed = summary.get("passed", 0)
        failed = summary.get("failed", 0) + summary.get("error", 0)

        table.add_row("Total", str(total))
        table.add_row("[green]Passed[/green]", f"[green]{passed}[/green]")
        table.add_row("[red]Failed[/red]", f"[red]{failed}[/red]")
        created  = sum(1 for r in bug_results if r.get("success") and not r.get("commented"))
        commented = sum(1 for r in bug_results if r.get("success") and r.get("commented"))
        table.add_row("New bugs created",    str(created))
        table.add_row("Existing bugs updated", str(commented))
        console.print(table)

        if bug_results:
            console.print("\n[bold]Jira Bug Actions:[/bold]")
            for r in bug_results:
                if r.get("success"):
                    if r.get("commented"):
                        console.print(f"  [yellow]💬[/yellow] {r['issue_key']}: commented on existing bug — {r['summary']}")
                    else:
                        console.print(f"  [green]✓[/green] {r['issue_key']}: new bug created — {r['summary']}")
                    console.print(f"    [dim]{r.get('jira_url', '')}[/dim]")
                elif r.get("dry_run"):
                    action = r['would_create'].get('action', 'create new')
                    console.print(f"  [yellow](dry-run)[/yellow] Would {action}: {r['would_create'].get('summary')}")
                else:
                    console.print(f"  [red]✗[/red] Failed: {r.get('error', '')}")
    else:
        print(f"\nTotal: {summary.get('total',0)} | Passed: {summary.get('passed',0)} | Failed: {summary.get('failed',0)}")
        print(f"Bugs logged: {sum(1 for r in bug_results if r.get('success'))}")


def save_bug_report(failures: list, analyses: list, bug_results: list, platform: str = ""):
    """Save a JSON bug report."""
    Path("reports").mkdir(exist_ok=True)
    report = {
        "generated_at": datetime.now().isoformat(),
        "failures": [
            {
                "test_id": f.get("test_id"),
                "analysis": a,
                "jira_result": r
            }
            for f, a, r in zip(failures, analyses, bug_results)
        ]
    }
    prefix = f"{platform}_" if platform else ""
    with open(f"reports/{prefix}bug_report.json", "w") as f:
        json.dump(report, f, indent=2)


# ─────────────────────────────────────────────
# Main CLI
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Run Playwright tests with AI failure analysis + Jira bug logging"
    )
    parser.add_argument("--tests", required=True, help="Path to test scripts directory")
    parser.add_argument("--project", default=config.jira_project_key, help="Jira project key")
    parser.add_argument("--markers", help="pytest markers to filter (e.g. 'smoke')")
    parser.add_argument("--dry-run", action="store_true", help="Analyse but don't log bugs to Jira")
    parser.add_argument("--skip-run", action="store_true", help="Skip test run, analyse existing report")
    parser.add_argument("--platform", default="", choices=["", "ios", "android", "web"],
                        help="Prefix report filenames with this platform (e.g. ios_test_results.json)")
    args = parser.parse_args()

    if RICH:
        console.rule("[bold cyan]Task 3: Test Runner + AI Bug Logger[/bold cyan]")

    runner = PlaywrightTestRunner(args.tests, platform=args.platform)
    analyser = AIFailureAnalyser()
    logger = JiraBugLogger(args.project)

    # Step 1: Run tests
    if not args.skip_run:
        if RICH:
            console.print("\n[bold]Step 1: Running tests...[/bold]")
        report = runner.run(args.markers)
        summary = report.get("summary", {})
        if RICH:
            console.print(
                f"\n[green]✓[/green] Tests complete: "
                f"{summary.get('passed',0)} passed, {summary.get('failed',0)} failed "
                f"[dim](full log: {runner.log_path})[/dim]"
            )
        else:
            print(
                f"Tests complete: {summary.get('passed',0)} passed, "
                f"{summary.get('failed',0)} failed (full log: {runner.log_path})"
            )
    else:
        if RICH:
            console.print("[yellow]Skipping test run, loading existing report...[/yellow]")
        try:
            with open(runner.report_path) as f:
                report = json.load(f)
        except FileNotFoundError:
            print(f"No existing report found at {runner.report_path}. Run without --skip-run.")
            sys.exit(1)

    # Step 2: Get failures
    failures = runner.get_failures(report)

    if not failures:
        rc = report.get("_returncode", 0)
        parse_err = report.get("_json_parse_error")
        if rc not in (0, None) or parse_err:
            # pytest exited non-zero but get_failures returned nothing — most
            # likely the JSON report is corrupt or pytest aborted before
            # writing per-test results. Don't pretend everything passed.
            reasons = [f"pytest exited with code {rc}"]
            if parse_err:
                reasons.append(f"report parse error: {parse_err}")
            msg = "; ".join(reasons)
            log_path = report.get("_log_path", runner.log_path)
            if RICH:
                console.print(
                    f"\n[bold yellow]Tests did not all pass, but no individual failures could be parsed.[/bold yellow]\n"
                    f"[dim]{msg}[/dim]\n"
                    f"[dim]Inspect the live log at {log_path}.[/dim]"
                )
            else:
                print(f"Tests did not all pass: {msg}")
                print(f"Inspect live log at {log_path}")
            sys.exit(2)
        if RICH:
            console.print("\n[bold green]All tests passed! No bugs to log.[/bold green]")
        else:
            print("All tests passed!")
        return

    if RICH:
        console.print(f"\n[bold]Step 2: Analysing {len(failures)} failures with AI...[/bold]")

    # Step 3: Analyse + log each failure
    analyses = []
    bug_results = []

    for failure in failures:
        if RICH:
            console.print(f"\n  Analysing [red]{failure['test_name']}[/red]...")

        analysis = analyser.analyse_failure(failure)
        analyses.append(analysis)

        if RICH:
            console.print(f"  [yellow]Root cause:[/yellow] {analysis.get('root_cause_category')}")
            console.print(f"  [yellow]Summary:[/yellow] {analysis.get('summary')}")
            console.print(f"  [cyan]Logging to Jira...[/cyan]", end=" ")

        result = logger.log_bug(analysis, failure, dry_run=args.dry_run)
        bug_results.append(result)

        if RICH:
            if result.get("dry_run"):
                console.print("[yellow](dry-run)[/yellow]")
            elif result.get("success"):
                console.print(f"[green]✓ {result['issue_key']}[/green]")
            else:
                console.print(f"[red]✗ {result.get('error', 'failed')}[/red]")

    # Step 4: Summary
    print_run_summary(report, failures, bug_results)
    save_bug_report(failures, analyses, bug_results, platform=args.platform)

    if RICH:
        console.print("\nNext step → Run Task 4 for self-healing on locator failures:")
        console.print("  [dim]python task4_self_healer/healing_runner.py --tests scripts/[/dim]\n")


if __name__ == "__main__":
    main()
