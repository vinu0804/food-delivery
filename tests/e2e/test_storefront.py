import re

from conftest import EXPECT_ENV
import pytest


def test_menu_loads_without_errors(store):
    assert store.locator(".dish").count() >= 13
    assert store.locator(".env-pill").inner_text().strip().startswith(EXPECT_ENV)
    assert store.js_errors == []


def test_search_and_veg_filter(store):
    store.fill("#search", "dosa")
    assert store.locator(".dish h3").all_inner_texts() == ["Masala Dosa"]
    store.fill("#search", "")
    store.check("#veg-only")
    assert store.locator(".diet.nonveg").count() == 0


def test_order_end_to_end(store):
    store.locator(".dish .add").first.click()
    store.click("#open-cart")
    store.fill("#f-name", "QA Tester")
    store.fill("#f-phone", "9876543210")
    store.fill("#f-address", "QA Lane 1, Test Nagar")
    store.click("#place-order")
    store.wait_for_selector("#track.open")
    assert re.fullmatch(r"ORD-[0-9A-F]{10}", store.inner_text("#track-id"))
    assert store.js_errors == []


def test_checkout_rejects_bad_phone(store):
    store.locator(".dish .add").first.click()
    store.click("#open-cart")
    store.fill("#f-name", "QA Tester")
    store.fill("#f-phone", "12345")
    store.fill("#f-address", "QA Lane 1, Test Nagar")
    store.click("#place-order")
    assert "10-digit mobile number" in store.inner_text("#form-error")
    assert not store.is_visible("#track.open")


# ---------- dev only: sign-in and Christmas features ----------
@pytest.mark.only_env("dev")
def test_dev_requires_sign_in(page):
    page.goto("/")
    assert page.url.endswith("/login")
    page.fill("input[name=name]", "Q")
    page.fill("input[name=phone]", "9876543210")
    page.click("button[type=submit]")
    assert "Enter your name" in page.inner_text(".error")


@pytest.mark.only_env("dev")
def test_dev_christmas_landing(store):
    assert store.get_attribute("html", "data-theme") == "christmas"
    assert store.is_visible("#countdown") or store.is_hidden("#countdown")   # hidden after 25 Dec
    assert store.locator(".chip", has_text="Christmas Feasts").count() == 1


@pytest.mark.only_env("dev")
def test_dev_feast_with_gift_wrap(store):
    store.locator(".chip", has_text="Christmas Feasts").click()
    feast = store.locator(".dish").first
    assert feast.locator(".save-badge").inner_text().startswith("Save ₹")
    feast.locator(".add").click()
    store.click("#open-cart")
    store.check("#f-gift")
    assert "Gift wrapping" in store.inner_text(".drawer-body")
    store.fill("#f-gift-msg", "Merry Christmas from QA")
    store.fill("#f-name", "QA Tester")
    store.fill("#f-phone", "9876543210")
    store.fill("#f-address", "QA Lane 1, Test Nagar")
    store.click("#place-order")
    store.wait_for_selector("#track.open")
    assert "Merry Christmas from QA" in store.inner_text("#track-gift")


# ---------- acc and prod: no sign-in, no Christmas ----------
@pytest.mark.only_env("acc", "prod")
def test_open_without_sign_in(page):
    page.goto("/")
    assert not page.url.endswith("/login")
    page.wait_for_selector(".dish")


@pytest.mark.only_env("acc", "prod")
def test_no_christmas_features(store):
    assert store.get_attribute("html", "data-theme") == "default"
    assert store.locator("#countdown").count() == 0
    assert store.locator(".chip", has_text="Christmas").count() == 0
    store.locator(".dish .add").first.click()
    store.click("#open-cart")
    assert store.locator("#f-gift").count() == 0
