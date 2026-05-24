"""
Root scripts/ conftest.

Lightweight: provides only fixtures/hooks that are universally safe across
platform subdirectories (android/, ios/, web tests at this root). Platform-
specific conftests (scripts/ios/conftest.py, scripts/android/conftest.py)
own their own driver/page fixtures.
"""
import pytest


def pytest_configure(config):
    for marker in (
        "smoke", "regression", "positive", "negative", "edge_case",
        "ui", "integration", "high", "medium", "low",
        "self_heal", "ios", "android",
        "auth", "search", "cart", "checkout", "scrum1",
        "registration",
    ):
        config.addinivalue_line("markers", f"{marker}: registered marker")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)