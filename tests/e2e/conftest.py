"""End-to-end browser tests (Playwright) against a running QuickBite stack.

  BASE_URL     where the site runs            (default http://localhost:8088)
  EXPECT_ENV   which environment's behaviour   dev | acc | prod (default acc)

dev expects sign-in and the Christmas features; acc and prod expect neither.
Screenshots of failing tests are saved to test-results/.
"""
import os
import pathlib

import pytest
from playwright.sync_api import sync_playwright

BASE_URL = os.getenv("BASE_URL", "http://localhost:8088").rstrip("/")
EXPECT_ENV = os.getenv("EXPECT_ENV", "acc")
RESULTS = pathlib.Path(os.getenv("RESULTS_DIR", "test-results"))


def pytest_report_header(config):
    return f"QuickBite E2E: BASE_URL={BASE_URL} EXPECT_ENV={EXPECT_ENV}"


def pytest_collection_modifyitems(config, items):
    for item in items:
        only = item.get_closest_marker("only_env")
        if only and EXPECT_ENV not in only.args:
            item.add_marker(pytest.mark.skip(reason=f"only for {', '.join(only.args)}"))


def pytest_configure(config):
    config.addinivalue_line("markers", "only_env(*envs): run the test only for these environments")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed and "page" in item.funcargs:
        RESULTS.mkdir(parents=True, exist_ok=True)
        item.funcargs["page"].screenshot(path=str(RESULTS / f"{item.name}.png"), full_page=True)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={"width": 1366, "height": 860}, base_url=BASE_URL)
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.js_errors = errors
    yield pg
    context.close()


@pytest.fixture
def store(page):
    """The storefront, signed in when the environment requires it, with the menu loaded."""
    page.goto("/")
    if page.url.endswith("/login"):
        page.fill("input[name=name]", "QA Tester")
        page.fill("input[name=phone]", "9876543210")
        page.click("button[type=submit]")
    page.wait_for_selector(".dish")
    return page
