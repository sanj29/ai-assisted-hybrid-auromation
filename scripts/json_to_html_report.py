#!/usr/bin/env python3
"""
Render a self-contained HTML report from a pytest-json-report file.

Usage:
    python3 scripts/json_to_html_report.py \
        --json reports/test_results.json \
        --out  reports/test_report.html
"""
import argparse
import base64
import html
import json
from datetime import datetime
from pathlib import Path

OUTCOME_COLOR = {
    "passed":  "#1e8a3b",
    "failed":  "#c0392b",
    "error":   "#e67e22",
    "skipped": "#7f8c8d",
    "xfailed": "#7f8c8d",
    "xpassed": "#1e8a3b",
}


def _embed_screenshot(path: str) -> str:
    """Return an inline <img> for a screenshot path, or empty string."""
    if not path:
        return ""
    p = Path(path)
    if not p.is_absolute():
        p = Path("reports") / p.name
    if not p.exists():
        return f'<div class="missing-shot">screenshot not found: {html.escape(str(p))}</div>'
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return f'<img class="shot" src="data:image/png;base64,{data}" alt="screenshot">'


def render(report: dict) -> str:
    summary = report.get("summary", {})
    tests   = report.get("tests", [])
    created = report.get("created")
    duration = report.get("duration", 0)
    when = (
        datetime.fromtimestamp(created).strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(created, (int, float)) else "—"
    )

    counts = {
        k: summary.get(k, 0)
        for k in ("passed", "failed", "error", "skipped", "xfailed", "xpassed")
    }
    total = summary.get("total") or sum(counts.values())

    rows = []
    for i, t in enumerate(tests, start=1):
        nodeid  = t.get("nodeid", "?")
        outcome = t.get("outcome", "?")
        dur     = (t.get("call", {}) or {}).get("duration", 0) or 0
        call    = t.get("call") or {}
        setup   = t.get("setup") or {}
        teardown = t.get("teardown") or {}

        traceback = ""
        for phase in (setup, call, teardown):
            if phase.get("outcome") in ("failed", "error") and phase.get("longrepr"):
                traceback = phase["longrepr"]
                break

        # Look for a screenshot whose filename contains the test function name.
        fn_name = nodeid.split("::")[-1].replace("[", "_").replace("]", "")
        shot_html = ""
        for png in sorted(Path("reports").glob("*.png")):
            if fn_name.split("_")[3:7] and any(
                tok in png.stem for tok in [fn_name[:60]]
            ):
                shot_html = _embed_screenshot(str(png))
                break
        if not shot_html:
            # Fallback: try direct match by full function name
            cand = Path("reports") / f"{fn_name}.png"
            if cand.exists():
                shot_html = _embed_screenshot(str(cand))

        color = OUTCOME_COLOR.get(outcome, "#333")
        details = f"<pre>{html.escape(traceback)}</pre>" if traceback else ""

        rows.append(f"""
        <details class="test {outcome}">
          <summary>
            <span class="badge" style="background:{color}">{outcome.upper()}</span>
            <span class="name">{html.escape(nodeid)}</span>
            <span class="dur">{dur:.2f}s</span>
          </summary>
          <div class="body">
            {details}
            {shot_html}
          </div>
        </details>
        """)

    pills = " ".join(
        f'<span class="pill" style="background:{OUTCOME_COLOR.get(k,"#333")}">{k}: {v}</span>'
        for k, v in counts.items() if v
    )

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Test Report</title>
<style>
  body {{ font-family: -apple-system, system-ui, sans-serif; margin: 24px; color:#222; }}
  h1 {{ margin: 0 0 4px 0; font-size: 22px; }}
  .meta {{ color: #666; margin-bottom: 16px; }}
  .pill {{ color:white; padding:4px 10px; border-radius:14px; font-size:12px; margin-right:6px; }}
  .badge {{ color:white; padding:2px 8px; border-radius:4px; font-size:11px; margin-right:8px; }}
  .test {{ border:1px solid #ddd; border-radius:6px; padding:8px 12px; margin:8px 0; background:#fafafa; }}
  .test.failed, .test.error {{ background:#fff4f1; border-color:#f0b8ad; }}
  .test summary {{ cursor:pointer; display:flex; gap:8px; align-items:center; }}
  .name {{ font-family: ui-monospace, Menlo, monospace; font-size:13px; flex:1; }}
  .dur {{ color:#666; font-size:12px; }}
  .body {{ margin-top:10px; }}
  pre {{ background:#1e1e1e; color:#eee; padding:12px; border-radius:6px; overflow:auto; font-size:12px; }}
  img.shot {{ max-width:480px; border:1px solid #ccc; margin-top:10px; border-radius:4px; }}
  .missing-shot {{ color:#888; font-size:12px; margin-top:6px; }}
</style></head>
<body>
  <h1>Test Report</h1>
  <div class="meta">Run: {when} • Duration: {duration:.1f}s • Total: {total}</div>
  <div>{pills}</div>
  <div class="results">{''.join(rows)}</div>
</body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="reports/test_results.json")
    ap.add_argument("--out",  default="reports/test_report.html")
    args = ap.parse_args()

    report = json.loads(Path(args.json).read_text())
    Path(args.out).write_text(render(report), encoding="utf-8")
    n = len(report.get("tests", []))
    print(f"Wrote {args.out} ({n} tests)")


if __name__ == "__main__":
    main()