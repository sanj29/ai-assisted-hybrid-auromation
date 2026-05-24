#!/usr/bin/env python3
"""
QA Automation Master Orchestrator
Runs the full end-to-end pipeline for Web, Native Mobile, and Hybrid apps.

  Task 1: Jira Stories → CSV Test Cases
  Task 2: CSV → Playwright / Appium / Hybrid Scripts
  Task 3: Run Tests + Auto Bug Logging to Jira
  Task 4: Self-Healing Runner + HTML Report

Usage:
    # Web (Playwright)
    python run_pipeline.py --project PROJ --sprint "Sprint 5"

    # Android native
    python run_pipeline.py --project PROJ --mobile --platform android --app-type native

    # iOS hybrid
    python run_pipeline.py --project PROJ --mobile --platform ios --app-type hybrid

    # Both web + mobile
    python run_pipeline.py --project PROJ --mobile --platform both --app-type hybrid

    # Demo (no real Jira/device)
    python run_pipeline.py --project PROJ --mock
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    from rich.console import Console
    from rich.panel import Panel
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None


TASKS = {
    1: {"name": "Jira Stories → CSV Test Cases",         "icon": "📋"},
    2: {"name": "CSV → Test Scripts",                    "icon": "🔧"},
    3: {"name": "Run Tests + AI Bug Logging",            "icon": "🧪"},
    4: {"name": "Self-Healing Runner + Report",          "icon": "🔄"},
}


def _run(cmd: list[str], base_dir: str, task_num: int) -> bool:
    task = TASKS[task_num]
    if RICH:
        console.rule(f"[bold cyan]{task['icon']} Task {task_num}: {task['name']}[/bold cyan]")
        console.print(f"[dim]$ {' '.join(cmd)}[/dim]\n")
    else:
        print(f"\n{'='*60}\nTask {task_num}: {task['name']}\n{'='*60}")

    result = subprocess.run(cmd, cwd=base_dir)
    ok = result.returncode == 0

    if RICH:
        status = "[bold green]✓ Complete[/bold green]" if ok else "[bold red]✗ Failed[/bold red]"
        console.print(f"\n{status}\n")
    return ok


def _prompt_review_test_cases(base_dir: str) -> None:
    csv_path = Path(base_dir) / "test_cases" / "test_cases.csv"
    if RICH:
        console.print()
        console.print(Panel.fit(
            f"[bold yellow]Review generated test cases?[/bold yellow]\n"
            f"[dim]File: {csv_path}[/dim]",
            border_style="yellow",
        ))

    while True:
        try:
            answer = input("Do you want to review the generated test cases before script generation? [y/N]: ").strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("y", "yes"):
            break
        if answer in ("", "n", "no"):
            if RICH:
                console.print("[dim]Skipping review — proceeding to Task 2.[/dim]\n")
            return

    if RICH:
        console.print(
            f"[cyan]Open and edit:[/cyan] {csv_path}\n"
            f"[dim]Save your changes, then return here to continue.[/dim]"
        )
    else:
        print(f"Open and edit: {csv_path}\nSave your changes, then return here to continue.")

    while True:
        try:
            done = input("Press Enter when you're done reviewing to continue with Task 2 (or type 'abort' to stop): ").strip().lower()
        except EOFError:
            done = ""
        if done == "abort":
            if RICH:
                console.print("[bold red]Pipeline aborted by user after test case review.[/bold red]")
            sys.exit(0)
        if done == "":
            if RICH:
                console.print("[green]Continuing with Task 2…[/green]\n")
            return


def _prompt_review_scripts(base_dir: str, platforms: list[str]) -> None:
    targets_lines = [f"scripts/{p}/  +  pages/{p}/" for p in platforms]
    if RICH:
        console.print()
        console.print(Panel.fit(
            "[bold yellow]Review generated test scripts?[/bold yellow]\n"
            + "\n".join(f"[dim]• {t}[/dim]" for t in targets_lines),
            border_style="yellow",
        ))

    while True:
        try:
            answer = input("Do you want to review the generated scripts before running tests? [y/N]: ").strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("y", "yes"):
            break
        if answer in ("", "n", "no"):
            if RICH:
                console.print("[dim]Skipping review — proceeding to Task 3.[/dim]\n")
            return

    if RICH:
        for line in targets_lines:
            console.print(f"[cyan]Open and edit files under:[/cyan] {line}")
        console.print("[dim]Save your changes, then return here to continue.[/dim]")
    else:
        for line in targets_lines:
            print(f"Open and edit files under: {line}")
        print("Save your changes, then return here to continue.")

    while True:
        try:
            done = input("Press Enter when you're done reviewing to continue with Task 3 (or type 'abort' to stop): ").strip().lower()
        except EOFError:
            done = ""
        if done == "abort":
            if RICH:
                console.print("[bold red]Pipeline aborted by user after script review.[/bold red]")
            sys.exit(0)
        if done == "":
            if RICH:
                console.print("[green]Continuing with Task 3…[/green]\n")
            return


def main():
    parser = argparse.ArgumentParser(description="QA Automation Pipeline Orchestrator")

    # Jira / scope
    parser.add_argument("--project",      default="PROJ",     help="Jira project key")
    parser.add_argument("--sprint",                           help="Sprint name (Task 1)")
    parser.add_argument("--issue",                            help="Single Jira issue key")
    parser.add_argument("--jql",                              help="Custom JQL query")
    parser.add_argument("--mock",         action="store_true", help="Use mock Jira data (no connection)")

    # Pipeline control
    parser.add_argument("--from-task",    type=int, default=1, choices=[1,2,3,4])
    parser.add_argument("--task",         type=int,            choices=[1,2,3,4], help="Run one task only")
    parser.add_argument("--dry-run",      action="store_true", help="Don't write bugs to Jira")
    parser.add_argument("--max-heal",     type=int, default=3, help="Max self-healing iterations")
    parser.add_argument("--report-dir",   default="reports")

    # Mobile
    parser.add_argument("--mobile",       action="store_true", help="Generate and run mobile tests")
    parser.add_argument("--platform",     default="android",   choices=["android", "ios", "both"],
                        help="Mobile platform (used when --mobile is set)")
    parser.add_argument("--app-type",     default="native",    choices=["native", "hybrid"],
                        help="App type: native (Appium) or hybrid (Appium + Playwright WebView)")
    parser.add_argument("--heal",         action="store_true", help="Enable mobile self-healing (Task 4)")

    args = parser.parse_args()
    base = str(Path(__file__).parent)
    py   = sys.executable

    tasks_to_run = [args.task] if args.task else list(range(args.from_task, 5))

    if RICH:
        mode = f"Mobile ({args.platform}/{args.app_type})" if args.mobile else "Web (Playwright)"
        console.print(Panel.fit(
            f"[bold cyan]AI QA Automation Pipeline[/bold cyan]\n"
            f"[dim]Mode: {mode} | Project: {args.project}[/dim]",
            border_style="cyan"
        ))
        console.print(f"[dim]Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]\n")

    # ── Build task args ──────────────────────────────────────────
    # Task 1 args are the same for web and mobile
    t1_args = [
        "task1_jira_to_csv/jira_test_generator.py",
        "--project", args.project,
        "--output", "test_cases/test_cases.csv",
    ]
    if args.mock:   t1_args += ["--mock"]
    if args.sprint: t1_args += ["--sprint", args.sprint]
    if args.issue:  t1_args += ["--issue",  args.issue]
    if args.jql:    t1_args += ["--jql",    args.jql]

    # Unified per-platform list — drives tasks 2, 3, and 4. Each platform writes
    # to its own scripts/<platform>/ subdir and produces <platform>-prefixed
    # reports (e.g. reports/ios_test_results.json).
    if args.mobile:
        platforms = ["ios", "android"] if args.platform == "both" else [args.platform]
    else:
        platforms = ["web"]
    scripts_dir = "scripts" if (args.mobile and args.platform == "both") else f"scripts/{platforms[0]}"

    def _t2_cmd_for(platform: str) -> list[str]:
        cmd = [
            py,
            "task2_generate_scripts/script_generator.py",
            "--input",    "test_cases/test_cases.csv",
            "--platform", platform,
            "--with-conftest",
            "--with-page-objects",
        ]
        if args.mock: cmd += ["--mock"]
        return cmd

    def _t3_cmd_for(platform: str) -> list[str]:
        cmd = [
            py,
            "task3_bug_logger/test_runner_with_logging.py",
            "--tests",    f"scripts/{platform}",
            "--project",  args.project,
            "--platform", platform,
        ]
        if args.dry_run or args.mock: cmd += ["--dry-run"]
        return cmd

    def _t4_cmd_for(platform: str) -> list[str]:
        return [
            py,
            "task4_self_healer/healing_runner.py",
            "--tests",             f"scripts/{platform}",
            "--report",            args.report_dir,
            "--max-heal-attempts", str(args.max_heal),
            "--platform",          platform,
        ]

    task_cmds = {1: [py] + t1_args}

    # ── Execute tasks ────────────────────────────────────────────
    per_platform_builders = {2: _t2_cmd_for, 3: _t3_cmd_for, 4: _t4_cmd_for}

    for num in tasks_to_run:
        if num in per_platform_builders:
            builder = per_platform_builders[num]
            ok = all(_run(builder(p), base, num) for p in platforms)
        else:
            ok = _run(task_cmds[num], base, num)
        if not ok and num < 3:
            if RICH:
                console.print(f"[bold red]Pipeline aborted at Task {num}[/bold red]")
            sys.exit(1)

        # After Task 1, give the user a chance to review the generated test cases
        # before script generation kicks off in Task 2.
        if num == 1 and 2 in tasks_to_run:
            _prompt_review_test_cases(base)

        # After Task 2, give the user a chance to review the generated scripts,
        # page objects, and conftest before tests are actually executed in Task 3.
        if num == 2 and 3 in tasks_to_run:
            _prompt_review_scripts(base, platforms)

    if RICH:
        console.rule("[bold green]Pipeline Complete[/bold green]")
        if args.mobile:
            console.print(f"  [cyan]Mobile Scripts:[/cyan]  {scripts_dir}/")
            console.print("  [cyan]Page Objects:[/cyan]    pages/")
        else:
            console.print(f"  [cyan]Web Scripts:[/cyan]     {scripts_dir}/")
            console.print("  [cyan]Page Objects:[/cyan]    pages/")
        console.print("  [cyan]Test Cases:[/cyan]      test_cases/test_cases.csv")
        console.print("  [cyan]Bug Report:[/cyan]      reports/bug_report.json")
        console.print(f"[dim]Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]\n")


if __name__ == "__main__":
    main()
