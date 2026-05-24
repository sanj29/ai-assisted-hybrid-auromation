#!/usr/bin/env python3
"""
Task 1: AI-Assisted Test Case Generator
Reads Jira stories via Jira REST API and generates structured test cases saved to CSV.

Auth modes (auto-detected):
  1. ANTHROPIC_API_KEY set → uses Anthropic SDK for AI generation
  2. No ANTHROPIC_API_KEY   → falls back to rule-based generation (no AI needed)

Jira auth (always required unless --mock):
  Set JIRA_URL, JIRA_EMAIL, JIRA_TOKEN in .env or as environment variables.
  Or pass --jira-url, --jira-email, --jira-token as CLI arguments.

Usage:
    python jira_test_generator.py --project SCRUM --sprint "Sprint 5"
    python jira_test_generator.py --issue SCRUM-123
    python jira_test_generator.py --jql "project=SCRUM AND issuetype=Story"
    python jira_test_generator.py --mock
"""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import requests

# ── Load config ───────────────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))
try:
    from config import config
except Exception as e:
    print(f"WARNING: Could not load config.py: {e}")
    config = None

# ── Optional rich ─────────────────────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.table import Table
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None

# ── Detect Claude availability (SDK preferred, CLI as fallback) ───────────────
_anthropic_api_key = (
    getattr(config, "anthropic_api_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")
)
HAS_ANTHROPIC_SDK = bool(_anthropic_api_key)
_anthropic_client = None

if HAS_ANTHROPIC_SDK:
    try:
        import anthropic as _anthropic_sdk
        _anthropic_client = _anthropic_sdk.Anthropic(api_key=_anthropic_api_key)
    except ImportError:
        HAS_ANTHROPIC_SDK = False
        print("WARNING: anthropic package not installed. Run: pip install anthropic")

# CLI fallback: the locally-installed `claude` binary uses Claude Code's own auth
# (no API key required). Same subprocess approach Task 2 uses.
HAS_CLAUDE_CLI = shutil.which("claude") is not None
HAS_AI = HAS_ANTHROPIC_SDK or HAS_CLAUDE_CLI

# Backwards-compat alias — older code paths may still reference HAS_ANTHROPIC.
HAS_ANTHROPIC = HAS_AI


def _cfg(attr: str, fallback: str = "") -> str:
    """Read a value from config, falling back to a default."""
    return getattr(config, attr, fallback) or fallback


def _call_claude(prompt: str, max_tokens: int = 4096) -> str:
    """
    Send a prompt to Claude. Uses the Anthropic SDK if ANTHROPIC_API_KEY is set,
    otherwise shells out to the local `claude` CLI (Claude Code), which carries
    its own auth and doesn't need an API key. Raises if neither is available.
    """
    if _anthropic_client is not None:
        msg = _anthropic_client.messages.create(
            model=_cfg("claude_model", "claude-sonnet-4-20250514"),
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip()

    if not HAS_CLAUDE_CLI:
        raise RuntimeError(
            "No Anthropic SDK key set and the `claude` CLI is not in PATH. "
            "Either install Claude Code or set ANTHROPIC_API_KEY."
        )

    result = subprocess.run(
        ["claude", "-p", prompt, "--output-format", "text"],
        capture_output=True, text=True, timeout=360,
    )
    if result.returncode != 0:
        raise RuntimeError(f"claude CLI error: {result.stderr[:500]}")
    return result.stdout.strip()


# ─────────────────────────────────────────────
# Jira REST Client
# ─────────────────────────────────────────────

class JiraRestClient:
    """Fetches Jira stories directly via the Jira REST API v3."""

    def __init__(self, url: str = "", email: str = "", token: str = ""):
        # CLI args take priority over config, which takes priority over env
        self.base_url = (url or _cfg("jira_url") or os.environ.get("JIRA_URL", "")).rstrip("/")
        self.email    = email or _cfg("jira_email") or os.environ.get("JIRA_EMAIL", "")
        self.token    = token or _cfg("jira_api_token") or os.environ.get("JIRA_TOKEN", "")

        missing = []
        if not self.base_url: missing.append("JIRA_URL")
        if not self.email:    missing.append("JIRA_EMAIL")
        if not self.token:    missing.append("JIRA_TOKEN")

        if missing:
            raise ValueError(
                f"Jira credentials missing: {', '.join(missing)}\n\n"
                "Set them as environment variables:\n"
                "  export JIRA_URL=https://your-org.atlassian.net\n"
                "  export JIRA_EMAIL=you@company.com\n"
                "  export JIRA_TOKEN=<api-token>\n\n"
                "Or pass them as CLI arguments:\n"
                "  --jira-url  --jira-email  --jira-token\n\n"
                "Get a free API token at:\n"
                "  https://id.atlassian.com/manage-profile/security/api-tokens\n\n"
                "Or use --mock for an offline demo."
            )

    @property
    def _auth(self):
        return (self.email, self.token)

    @property
    def _headers(self):
        return {"Accept": "application/json", "Content-Type": "application/json"}

    def fetch_stories(self, jql: str, max_results: int = 50) -> list[dict]:
        if RICH:
            console.print(f"[cyan]Fetching Jira stories:[/cyan] {jql}")

        # Atlassian deprecated /rest/api/3/search in favor of /rest/api/3/search/jql.
        # The new endpoint is paginated via nextPageToken.
        url     = f"{self.base_url}/rest/api/3/search/jql"
        fields  = [
            "summary", "description", "issuetype", "priority",
            "labels", "components", "customfield_10016", "reporter", "assignee",
        ]
        issues: list[dict] = []
        next_token: str | None = None

        try:
            while True:
                payload: dict = {
                    "jql":        jql,
                    "maxResults": max_results,
                    "fields":     fields,
                }
                if next_token:
                    payload["nextPageToken"] = next_token

                resp = requests.post(
                    url, json=payload, auth=self._auth,
                    headers=self._headers, timeout=30
                )
                resp.raise_for_status()
                data = resp.json()
                issues.extend(data.get("issues", []))
                if data.get("isLast", True) or not data.get("nextPageToken"):
                    break
                next_token = data["nextPageToken"]
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            if status == 401:
                raise ValueError(
                    "Jira returned 401 Unauthorized.\n"
                    "Check that JIRA_EMAIL and JIRA_TOKEN are correct.\n"
                    "Your token may have expired — generate a new one at:\n"
                    "  https://id.atlassian.com/manage-profile/security/api-tokens"
                ) from e
            if status == 400:
                raise ValueError(
                    f"Jira rejected the JQL query (400 Bad Request).\n"
                    f"Query: {jql}\n"
                    f"Response: {e.response.text[:300]}"
                ) from e
            raise

        stories = [self._parse_issue(i) for i in issues]

        if RICH:
            console.print(f"[green]✓ Fetched {len(stories)} stories[/green]")
        return stories

    def _parse_issue(self, issue: dict) -> dict:
        f = issue.get("fields", {})

        description_raw = f.get("description") or ""
        description     = (
            _extract_adf_text(description_raw)
            if isinstance(description_raw, dict)
            else str(description_raw)
        )

        return {
            "key":                 issue.get("key", ""),
            "summary":             f.get("summary", ""),
            "description":         description,
            "acceptance_criteria": _extract_acceptance_criteria(description),
            "issue_type":          (f.get("issuetype") or {}).get("name", ""),
            "priority":            (f.get("priority")  or {}).get("name", "Medium"),
            "labels":              f.get("labels", []),
            "components":          [c.get("name", "") for c in f.get("components", [])],
            "story_points":        f.get("customfield_10016"),  # standard story points field
            "reporter":            ((f.get("reporter")  or {}).get("displayName", "")),
            "assignee":            ((f.get("assignee")  or {}).get("displayName", "")),
        }


# ─────────────────────────────────────────────
# ADF / text helpers
# ─────────────────────────────────────────────

def _extract_adf_text(adf) -> str:
    """Recursively extract plain text from Atlassian Document Format (ADF)."""
    if isinstance(adf, str):
        return adf
    if not isinstance(adf, dict):
        return ""
    parts = []
    for node in adf.get("content", []):
        if node.get("type") == "text":
            parts.append(node.get("text", ""))
        else:
            parts.append(_extract_adf_text(node))
    return " ".join(p for p in parts if p).strip()


def _extract_acceptance_criteria(description: str) -> str:
    """Extract the acceptance criteria section from a description string."""
    lower = description.lower()
    for marker in ["acceptance criteria", "acceptance criterion", "ac:"]:
        idx = lower.find(marker)
        if idx != -1:
            return description[idx: idx + 1000].strip()
    return "Not specified"


# ─────────────────────────────────────────────
# AI Test Case Generator
# ─────────────────────────────────────────────

class AITestCaseGenerator:
    """
    Generates test cases for Jira stories.

    - ANTHROPIC_API_KEY set    → Anthropic SDK (claude model from config)
    - `claude` CLI in PATH     → local Claude Code subprocess (no key needed)
    - Neither available        → rule-based generation from acceptance criteria
    - --mock flag              → hardcoded demo test cases
    """

    def __init__(self, mock: bool = False):
        self.mock   = mock
        self.use_ai = HAS_AI and not mock
        self.model  = _cfg("claude_model", "claude-sonnet-4-20250514")

        if RICH:
            if mock:
                mode = "mock (hardcoded)"
            elif self.use_ai and _anthropic_client is not None:
                mode = f"Anthropic SDK ({self.model})"
            elif self.use_ai:
                mode = "Claude Code CLI (local subprocess — no API key)"
            else:
                mode = "rule-based (set ANTHROPIC_API_KEY or install `claude` CLI to enable AI)"
            console.print(f"[dim]Test generator mode: {mode}[/dim]")

    def generate_test_cases(self, story: dict) -> list[dict]:
        if self.mock:
            return self._mock_test_cases(story)
        if self.use_ai:
            return self._ai_test_cases(story)
        return self._rule_based_test_cases(story)

    # ── Anthropic SDK ─────────────────────────────────────────────────────────

    def _ai_test_cases(self, story: dict) -> list[dict]:
        story_key = story.get("key", "UNKNOWN")

        prompt = f"""You are a senior QA engineer. Generate comprehensive test cases for the following Jira story.

=== JIRA STORY ===
Key: {story.get('key', 'N/A')}
Summary: {story.get('summary', '')}
Description: {story.get('description', 'No description')}
Acceptance Criteria: {story.get('acceptance_criteria', 'Not specified')}
Priority: {story.get('priority', 'Medium')}
Labels: {', '.join(story.get('labels', []))}
Components: {', '.join(story.get('components', []))}
=== END ===

Generate test cases covering:
1. Happy path / positive scenarios
2. Negative / error scenarios
3. Edge cases and boundary conditions
4. UI/UX validation (if applicable)
5. Integration/API checks (if applicable)

Return a JSON array where each test case has exactly these fields:
{{
  "test_id": "TC_{story_key}_001",
  "jira_story": "{story_key}",
  "story_summary": "...",
  "test_title": "descriptive title",
  "test_type": "Positive|Negative|Edge Case|UI|Integration",
  "priority": "High|Medium|Low",
  "preconditions": "what must be true before the test runs",
  "test_steps": ["step 1", "step 2", "step 3"],
  "expected_result": "what should happen",
  "test_data": "any specific data needed",
  "tags": ["smoke", "regression"],
  "automation_complexity": "Easy|Medium|Hard",
  "playwright_hints": "locator strategies, user flows, or API endpoints to mock"
}}

Return ONLY a valid JSON array. No markdown fences, no explanation."""

        try:
            raw = _call_claude(prompt, max_tokens=4096)
        except Exception as e:
            if RICH:
                console.print(f"[red]Claude call failed for {story_key}: {e}[/red]")
                console.print("[yellow]Falling back to rule-based generation.[/yellow]")
            return self._rule_based_test_cases(story)

        # Strip markdown fences if model adds them anyway
        raw = re.sub(r"^```(?:json)?", "", raw, flags=re.MULTILINE)
        raw = re.sub(r"```$", "", raw, flags=re.MULTILINE)
        raw = raw.strip()

        try:
            test_cases = json.loads(raw)
        except json.JSONDecodeError:
            if RICH:
                console.print(f"[yellow]Could not parse AI JSON for {story_key} — using rule-based fallback.[/yellow]")
            return self._rule_based_test_cases(story)

        return self._normalise(test_cases)

    # ── Rule-based fallback ───────────────────────────────────────────────────

    def _rule_based_test_cases(self, story: dict) -> list[dict]:
        """
        Generate structured test cases by parsing acceptance criteria lines.
        No AI or API key required.
        """
        key     = story.get("key", "UNKNOWN")
        summary = story.get("summary", "Feature")
        ac      = story.get("acceptance_criteria", "")
        prio    = story.get("priority", "Medium")

        ac_lines = [
            line.strip().lstrip("0123456789.-) ")
            for line in ac.splitlines()
            if line.strip() and line.strip().lower() not in (
                "not specified", "acceptance criteria", "acceptance criterion", "ac:"
            )
        ]

        base = {
            "jira_story":            key,
            "story_summary":         summary,
            "priority":              prio,
            "test_data":             "Standard test data set",
            "automation_complexity": "Medium",
            "playwright_hints":      "Prefer getByRole() and data-testid locators",
        }

        cases = []

        # One positive test per acceptance criterion
        for i, criterion in enumerate(ac_lines, start=1):
            cases.append({
                **base,
                "test_id":         f"TC_{key}_{i:03d}",
                "test_title":      f"Verify: {criterion[:80]}",
                "test_type":       "Positive",
                "preconditions":   "User is authenticated and on the relevant page",
                "test_steps":      (
                    f"Navigate to the feature | "
                    f"Perform the action related to: {criterion[:60]} | "
                    f"Verify the outcome"
                ),
                "expected_result": criterion,
                "tags":            "regression, ac-coverage",
            })

        idx = len(ac_lines) + 1

        # Generic negative test
        cases.append({
            **base,
            "test_id":         f"TC_{key}_{idx:03d}",
            "test_title":      f"Negative: invalid input for {summary[:50]}",
            "test_type":       "Negative",
            "preconditions":   "User is authenticated",
            "test_steps":      (
                "Navigate to the feature | "
                "Submit invalid or empty data | "
                "Observe the system response"
            ),
            "expected_result": "Appropriate validation error is shown; no data is corrupted",
            "tags":            "negative, validation",
        })

        # Generic edge case
        cases.append({
            **base,
            "test_id":         f"TC_{key}_{idx+1:03d}",
            "test_title":      f"Edge case: boundary values for {summary[:45]}",
            "test_type":       "Edge Case",
            "preconditions":   "User is authenticated",
            "test_steps":      (
                "Navigate to the feature | "
                "Enter a boundary or extreme value | "
                "Submit and verify behaviour"
            ),
            "expected_result": "System handles the boundary value gracefully without errors",
            "tags":            "edge-case, boundary",
        })

        # Smoke test
        cases.append({
            **base,
            "test_id":               f"TC_{key}_{idx+2:03d}",
            "test_title":            f"Smoke: primary flow for {summary[:50]}",
            "test_type":             "Positive",
            "preconditions":         "User is authenticated",
            "test_steps":            (
                "Navigate to the feature | "
                "Complete the primary happy-path flow | "
                "Confirm the success state"
            ),
            "expected_result":       "Core functionality works end-to-end",
            "tags":                  "smoke, happy-path",
            "automation_complexity": "Easy",
        })

        return cases

    # ── Mock (offline demo) ───────────────────────────────────────────────────

    def _mock_test_cases(self, story: dict) -> list[dict]:
        key     = story.get("key", "MOCK")
        summary = story.get("summary", "Feature")
        base = {
            "jira_story":            key,
            "story_summary":         summary,
            "priority":              story.get("priority", "Medium"),
            "test_data":             "N/A",
            "automation_complexity": "Medium",
            "playwright_hints":      "Use data-testid attributes",
        }
        return [
            {**base,
             "test_id": f"TC_{key}_001", "test_title": f"Happy path: {summary[:50]}",
             "test_type": "Positive", "preconditions": "User is logged in",
             "test_steps": "Navigate | Perform primary action | Verify result",
             "expected_result": "Feature works as expected", "tags": "smoke, happy-path"},
            {**base,
             "test_id": f"TC_{key}_002", "test_title": f"Negative: invalid input for {summary[:40]}",
             "test_type": "Negative", "preconditions": "User is logged in",
             "test_steps": "Navigate | Submit invalid data | Verify error",
             "expected_result": "Appropriate error message displayed", "tags": "negative, validation"},
            {**base,
             "test_id": f"TC_{key}_003", "test_title": f"Edge case: boundary for {summary[:35]}",
             "test_type": "Edge Case", "preconditions": "User is logged in",
             "test_steps": "Navigate | Enter boundary value | Submit | Verify",
             "expected_result": "System handles boundary value gracefully", "tags": "edge-case, boundary"},
        ]

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _normalise(test_cases: list[dict]) -> list[dict]:
        """Flatten list fields to strings for CSV compatibility."""
        for tc in test_cases:
            if isinstance(tc.get("test_steps"), list):
                tc["test_steps"] = " | ".join(tc["test_steps"])
            if isinstance(tc.get("tags"), list):
                tc["tags"] = ", ".join(tc["tags"])
        return test_cases


# ─────────────────────────────────────────────
# CSV Writer
# ─────────────────────────────────────────────

CSV_FIELDS = [
    "test_id", "jira_story", "story_summary", "test_title", "test_type",
    "priority", "preconditions", "test_steps", "expected_result",
    "test_data", "tags", "automation_complexity", "playwright_hints",
    "generated_at", "status",
]

# Output directory from config, falling back to "test_cases".
# Resolved against the project root (script's parent dir) when the configured
# value is a relative path — keeps behavior CWD-independent.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_OUTPUT_DIR_RAW = _cfg("test_cases_dir", "test_cases")
_OUTPUT_DIR = (
    str(_PROJECT_ROOT / _OUTPUT_DIR_RAW)
    if not Path(_OUTPUT_DIR_RAW).is_absolute()
    else _OUTPUT_DIR_RAW
)


def save_to_csv(test_cases: list[dict], output_path: str) -> int:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().isoformat()
    for tc in test_cases:
        tc.setdefault("generated_at", ts)
        tc.setdefault("status", "Ready")

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(test_cases)

    return len(test_cases)


def print_summary(test_cases: list[dict]):
    if not RICH:
        print(f"\nGenerated {len(test_cases)} test cases.")
        return

    table = Table(title="Generated Test Cases", show_lines=True)
    table.add_column("Test ID",    style="cyan",    no_wrap=True)
    table.add_column("Story",      style="magenta")
    table.add_column("Title",      style="white",   max_width=40)
    table.add_column("Type",       style="yellow")
    table.add_column("Priority",   style="red")
    table.add_column("Complexity", style="green")

    for tc in test_cases[:20]:
        table.add_row(
            tc.get("test_id", ""),
            tc.get("jira_story", ""),
            tc.get("test_title", "")[:40],
            tc.get("test_type", ""),
            tc.get("priority", ""),
            tc.get("automation_complexity", ""),
        )

    console.print(table)
    if len(test_cases) > 20:
        console.print(f"[dim]... and {len(test_cases) - 20} more[/dim]")


# ─────────────────────────────────────────────
# JQL builder
# ─────────────────────────────────────────────

def build_jql(args) -> str:
    if args.jql:
        return args.jql

    if args.issue:
        match = re.search(r"([A-Z][A-Z0-9_]+-\d+)", args.issue)
        key = match.group(1) if match else args.issue
        return f"key = {key}"

    project = args.project or _cfg("jira_project_key", "SCRUM")
    jql = (
        f'project = "{project}" AND issuetype in (Story, Task) '
        f'AND status in ("To Do", "In Progress", "In Review")'
    )
    if args.sprint:
        jql += f' AND sprint = "{args.sprint}"'
    if args.label:
        jql += f' AND labels = "{args.label}"'
    return jql


# ─────────────────────────────────────────────
# Mock stories (offline demo)
# ─────────────────────────────────────────────

def get_mock_stories() -> list[dict]:
    return [
        {
            "key": "PROJ-101",
            "summary": "User Login with Email and Password",
            "description": "As a user I want to log in with email and password to access my account.",
            "acceptance_criteria": (
                "1. User can log in with valid email and password\n"
                "2. Error shown for invalid credentials\n"
                "3. Account locked after 5 failed attempts\n"
                "4. Remember me persists session for 30 days"
            ),
            "issue_type": "Story", "priority": "High",
            "labels": ["auth", "smoke"], "components": ["Authentication"],
            "story_points": 5, "reporter": "PM Team", "assignee": "Dev Team",
        },
        {
            "key": "PROJ-102",
            "summary": "Product Search with Filters",
            "description": "As a shopper I want to search and filter products to find what I need quickly.",
            "acceptance_criteria": (
                "1. Search returns relevant results\n"
                "2. Can filter by category, price range, and rating\n"
                "3. Search is debounced (300ms)\n"
                "4. No-results state shown with suggestions\n"
                "5. Results paginated at 20 per page"
            ),
            "issue_type": "Story", "priority": "High",
            "labels": ["search", "catalog"], "components": ["Search", "Catalog"],
            "story_points": 8, "reporter": "PM Team", "assignee": "Dev Team",
        },
    ]


# ─────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Generate test cases from Jira stories (AI or rule-based)"
    )
    parser.add_argument("--project",      default=None,  help="Jira project key (default from config)")
    parser.add_argument("--sprint",                      help="Sprint name")
    parser.add_argument("--issue",                       help="Single issue key or full URL (e.g. SCRUM-123)")
    parser.add_argument("--jql",                         help="Custom JQL query")
    parser.add_argument("--label",                       help="Filter by label")
    parser.add_argument("--output",       default=None,  help="Output CSV path (default: one file per key at test_cases/<KEY>_test_case.csv)")
    parser.add_argument("--mock",         action="store_true", help="Use mock stories — no Jira or AI needed")
    parser.add_argument("--stories-file",                help="Path to pre-fetched stories JSON (skips Jira fetch)")
    # Credential overrides (take priority over config/env)
    parser.add_argument("--jira-url",     default="",   help="Jira base URL")
    parser.add_argument("--jira-email",   default="",   help="Jira account email")
    parser.add_argument("--jira-token",   default="",   help="Jira API token")
    args = parser.parse_args()

    if RICH:
        console.rule("[bold cyan]Task 1: Jira → AI Test Case Generator[/bold cyan]")
        if HAS_ANTHROPIC_SDK:
            ai_label = f"Anthropic SDK ✓ ({_cfg('claude_model', 'claude-sonnet-4-20250514')})"
        elif HAS_CLAUDE_CLI:
            ai_label = "Claude Code CLI ✓ (local subprocess, no API key)"
        else:
            ai_label = "Rule-based (no ANTHROPIC_API_KEY and no `claude` CLI)"
        console.print(f"  AI backend : [bold]{ai_label}[/bold]")
        console.print(f"  Jira URL   : [dim]{_cfg('jira_url', 'from CLI args or env')}[/dim]\n")

    # ── Step 1: Fetch stories ─────────────────────────────────────────────────
    if args.mock:
        stories = get_mock_stories()
        if RICH:
            console.print("[yellow]Using mock Jira stories (--mock)[/yellow]")
        else:
            print("Using mock Jira stories...")

    elif args.stories_file:
        with open(args.stories_file) as f:
            stories = json.load(f)
        print(f"Loaded {len(stories)} stories from {args.stories_file}")

    else:
        jql = build_jql(args)
        try:
            jira   = JiraRestClient(url=args.jira_url, email=args.jira_email, token=args.jira_token)
            stories = jira.fetch_stories(jql)
        except ValueError as e:
            if RICH:
                console.print(f"[red]Configuration error:[/red]\n{e}")
            else:
                print(f"\nERROR: {e}")
            sys.exit(1)
        except requests.HTTPError as e:
            if RICH:
                console.print(f"[red]Jira API error:[/red] {e}")
            else:
                print(f"\nJira API error: {e}")
            sys.exit(1)

    if not stories:
        print("No stories found. Use --mock for demo mode.")
        sys.exit(1)

    if RICH:
        console.print(f"[bold]Found {len(stories)} stories to process[/bold]\n")

    # ── Step 2: Generate test cases ───────────────────────────────────────────
    # Always skip stories that already have a per-key CSV in <_OUTPUT_DIR>.
    # In per-key mode (no --output): skip entirely, no rewrite.
    # In single-file mode (--output set): load the existing per-key CSV's rows
    # and fold them into the combined output so the bundle stays complete.
    per_key_mode  = not args.output
    generator     = AITestCaseGenerator(mock=args.mock)
    all_test_cases = []

    for story in stories:
        key = story.get("key", "UNKNOWN")
        existing_path = Path(f"{_OUTPUT_DIR}/{key}_test_case.csv")

        if existing_path.exists():
            if per_key_mode:
                if RICH:
                    console.print(
                        f"  [yellow]⤳ Skipping [cyan]{key}[/cyan] — "
                        f"{existing_path} already exists[/yellow]"
                    )
                else:
                    print(f"Skipping {key} — {existing_path} already exists")
                continue

            # Single-file mode: load existing rows instead of regenerating.
            with open(existing_path, newline="", encoding="utf-8") as f:
                existing_rows = list(csv.DictReader(f))
            all_test_cases.extend(existing_rows)
            if RICH:
                console.print(
                    f"  [yellow]⤳ Reusing [cyan]{key}[/cyan] — "
                    f"loaded {len(existing_rows)} test cases from {existing_path}[/yellow]"
                )
            else:
                print(f"Reusing {key} — loaded {len(existing_rows)} from {existing_path}")
            continue

        if RICH:
            console.print(
                f"  Generating for [cyan]{key}[/cyan]: "
                f"{story.get('summary', '')[:60]}..."
            )
        tcs = generator.generate_test_cases(story)
        all_test_cases.extend(tcs)
        if RICH:
            console.print(f"  [green]✓ {len(tcs)} test cases[/green]")

    if not all_test_cases:
        if RICH:
            console.print("\n[yellow]Nothing to write — all stories were skipped.[/yellow]")
        else:
            print("\nNothing to write — all stories were skipped.")
        return

    # ── Step 3: Save CSV(s) ───────────────────────────────────────────────────
    # If --output is explicitly given, write everything to that single file.
    # Otherwise, write one CSV per Jira key: <output_dir>/<KEY>_test_case.csv
    print_summary(all_test_cases)

    if args.output:
        count = save_to_csv(all_test_cases, args.output)
        if RICH:
            console.print(f"\n[bold green]✓ {count} test cases saved to:[/bold green] {args.output}")
            console.print("\nNext → Task 2 (generate Playwright scripts):")
            console.print(f"  [dim]python task2_generate_scripts/script_generator.py --input {args.output}[/dim]\n")
        else:
            print(f"\n✓ {count} test cases saved to: {args.output}")
        return

    by_key: dict[str, list[dict]] = {}
    for tc in all_test_cases:
        by_key.setdefault(tc.get("jira_story", "UNKNOWN"), []).append(tc)

    output_paths = []
    for key, tcs in by_key.items():
        path = f"{_OUTPUT_DIR}/{key}_test_case.csv"
        count = save_to_csv(tcs, path)
        output_paths.append((path, count))
        if RICH:
            console.print(f"[bold green]✓ {count} test cases saved to:[/bold green] {path}")
        else:
            print(f"✓ {count} test cases saved to: {path}")

    if RICH and output_paths:
        console.print("\nNext → Task 2 (generate Playwright scripts):")
        for path, _ in output_paths:
            console.print(f"  [dim]python task2_generate_scripts/script_generator.py --input {path}[/dim]")
        console.print()


if __name__ == "__main__":
    main()