I've prepared the Page Object Model file but need permission to write it. The file `pages/scrum_81_pages.py` contains a `LoginPage` class with:

- Class-level `LOCATORS` dict (for self-healer patching) using `data-testid` priority
- `__init__(self, page)` constructor with `BASE_URL` env var support
- Locator properties (email, password, submit, errors, links, SSO/biometric, badges) using the preferred locator strategy (label/role/test-id)
- Action methods: `fill_email`, `fill_password`, `click_submit`, `submit_with_enter`, `login`, link clicks, `press_tab`
- Wait/assertion methods: `wait_for_logged_in`, `expect_invalid_credentials_visible`, `expect_submit_aria_busy`, `expect_password_masked`, `expect_email_focused`, `expect_security_badges_visible`
- Network helpers covering the test-case hints: `mock_login_success/invalid_credentials/lockout_after/network_error/delay`, plus listeners `track_login_requests`, `track_failed_requests`, `track_console`, `track_page_errors`
- `screenshot()` for failures

Please approve the write to create the file.