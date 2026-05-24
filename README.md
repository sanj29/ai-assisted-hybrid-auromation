# AI-Assisted QA Automation Framework

End-to-end AI-powered test automation: Jira → Test Cases → Scripts → Auto-Healing.
Supports **Web (Playwright)**, **Android/iOS Native (Appium)**, and **Hybrid apps**.

## Architecture

```
Task 1: Jira Stories → CSV Test Cases        (Jira MCP + Claude AI)
Task 2: CSV → Web / Native / Hybrid Scripts  (Claude AI)
Task 3: Run Tests → Auto Bug Logging         (pytest + Jira MCP)
Task 4: Failure → Self-Heal → Report         (Claude AI)
```

### Mobile layer

```
mobile/
├── driver_factory.py      # Unified Appium driver (Android + iOS, native + hybrid)
├── conftest.py            # pytest fixtures for all mobile driver types
├── self_healer.py         # AI healer for Appium + WebView locators
├── script_generator.py    # Generates Appium/hybrid scripts from CSV
├── test_runner.py         # Runs mobile tests + logs Jira bugs
├── pages/
│   ├── base_page.py       # MobileBasePage + HybridBasePage
│   └── login_page.py      # Example native + hybrid page objects
└── scripts/
    ├── test_*_android_native.py   # Generated native Appium tests
    └── test_*_android_hybrid.py   # Generated Appium + Playwright tests
```

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
# Install Appium globally
npm install -g appium
appium driver install uiautomator2    # Android
appium driver install xcuitest         # iOS
```

## Environment Variables

```bash
# Required
export ANTHROPIC_API_KEY="sk-ant-..."
export JIRA_URL="https://yourorg.atlassian.net"
export JIRA_PROJECT_KEY="PROJ"

# Mobile — Android
export ANDROID_DEVICE_NAME="emulator-5554"
export ANDROID_PLATFORM_VERSION="13.0"
export ANDROID_APP_PATH="/path/to/app.apk"       # or:
export ANDROID_APP_PACKAGE="com.example.app"
export ANDROID_APP_ACTIVITY=".MainActivity"

# Mobile — iOS
export IOS_DEVICE_NAME="iPhone 15"
export IOS_PLATFORM_VERSION="17.0"
export IOS_APP_PATH="/path/to/app.app"            # or:
export IOS_BUNDLE_ID="com.example.app"
export IOS_UDID="auto"                            # real device

# Hybrid (optional)
export PLAYWRIGHT_CDP_URL="http://localhost:9222"  # if auto-detect fails
export WEBVIEW_CONTEXT="WEBVIEW"
```

## Running the Pipeline

```bash
# ── Web (Playwright) ──────────────────────────────────────────
python run_pipeline.py --project PROJ --sprint "Sprint 5"

# ── Android native ────────────────────────────────────────────
appium &   # start Appium server first
python run_pipeline.py --project PROJ --mobile --platform android --app-type native

# ── iOS native ────────────────────────────────────────────────
python run_pipeline.py --project PROJ --mobile --platform ios --app-type native

# ── Android hybrid (Appium + Playwright WebView) ──────────────
python run_pipeline.py --project PROJ --mobile --platform android --app-type hybrid

# ── Both platforms ────────────────────────────────────────────
python run_pipeline.py --project PROJ --mobile --platform both --app-type native

# ── With self-healing ─────────────────────────────────────────
python run_pipeline.py --project PROJ --mobile --platform android --heal

# ── Individual tasks ──────────────────────────────────────────
python task1_jira_to_csv/jira_test_generator.py --project PROJ
python mobile/script_generator.py --input test_cases/test_cases.csv --platform android --app-type native
python mobile/test_runner.py --tests mobile/scripts/ --platform android --app-type native
python mobile/test_runner.py --tests mobile/scripts/ --platform android --heal
```

## Locator Healing — Native vs Hybrid

| Context | Locator Types | Healer Strategy |
|---------|--------------|-----------------|
| Native Android | `AppiumBy.ACCESSIBILITY_ID`, `AppiumBy.ID`, `AppiumBy.XPATH` | AI scans XML page source to find alternative |
| Native iOS | `AppiumBy.ACCESSIBILITY_ID`, `AppiumBy.IOS_PREDICATE`, `AppiumBy.IOS_CLASS_CHAIN` | AI scans XML page source to find alternative |
| Hybrid WebView | `data-testid`, CSS, ARIA role, text | Same Playwright DOM healing as web tests |

Healed locators are persisted in `reports/mobile_healed_locators.json`.
