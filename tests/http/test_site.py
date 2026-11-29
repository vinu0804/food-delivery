"""End-to-end checks over HTTP: the same flows as the browser tests, without a browser."""
import re

import pytest


def static_refs(html):
    return sorted(set(re.findall(r'(?:href|src)="(/static/[^"]+)"', html)))


# ---------- every environment ----------
def test_menu_is_complete(menu, env):
    assert menu["environment"] == env
    assert menu["currency"] == "INR"
    assert len(menu["items"]) >= 13
    for item in menu["items"]:
        assert item["name"] and item["price"] > 0 and isinstance(item["veg"], bool)
    names = [i["name"] for i in menu["items"]]
    assert "Masala Dosa" in names
    assert any(i["veg"] for i in menu["items"]) and any(not i["veg"] for i in menu["items"])


def test_single_menu_item(client, menu):
    first = menu["items"][0]
    r = client.get("menu", f"/api/menu/{first['id']}")
    assert r.status == 200 and r.json()["name"] == first["name"]
    assert client.get("menu", "/api/menu/999999").status == 404


def test_order_end_to_end(client, menu, env):
    dish = menu["items"][0]
    r = client.post("order", "/api/orders", json_body={
        "customer": "QA Tester", "address": "QA Lane 1, Test Nagar",
        "items": [{"id": dish["id"], "quantity": 2}],
    })
    assert r.status == 201, r.text
    order = r.json()
    assert re.fullmatch(r"ORD-[0-9A-F]{10}", order["order_id"])
    assert order["status"] == "CONFIRMED" and order["environment"] == env
    assert order["items"] == [{"id": dish["id"], "quantity": 2}]


@pytest.mark.parametrize("payload", [{}, {"items": []}, {"items": [{"id": 1, "quantity": 0}]},
                                     {"items": [{"id": 1}], "gift_wrap": "yes"}])
def test_order_rejects_bad_input(client, payload):
    r = client.post("order", "/api/orders", json_body=payload)
    assert r.status == 400 and r.json()["error"] == "invalid_request"


def test_store_page_renders(signed_in, env):
    r = signed_in.get("frontend", "/")
    assert r.status == 200
    assert f'class="env-pill env-{env}"' in r.text
    assert 'id="place-order"' in r.text


def test_page_assets_load(signed_in):
    """Every stylesheet, script and image the pages reference must exist (catches broken images)."""
    pages = [signed_in.get("frontend", "/").text, signed_in.get("frontend", "/login").text]
    for ref in sorted({ref for html in pages for ref in static_refs(html)}):
        assert signed_in.get("frontend", ref).status == 200, ref


def test_config_reports_environment(signed_in, env):
    r = signed_in.get("frontend", "/config.json")
    assert r.status == 200 and r.json()["environment"] == env


# ---------- dev only: sign-in and Christmas ----------
@pytest.mark.only_env("dev")
def test_dev_requires_sign_in(client):
    r = client.get("frontend", "/")
    assert r.status == 302 and r.headers["Location"].endswith("/login")
    assert client.get("frontend", "/login").status == 200


@pytest.mark.only_env("dev")
@pytest.mark.parametrize("form, message", [
    ({"name": "Q", "phone": "9876543210"}, "Enter your name"),
    ({"name": "QA Tester", "phone": "12345"}, "10-digit mobile number"),
])
def test_dev_sign_in_rejects_bad_input(client, form, message):
    r = client.post("frontend", "/login", form=form)
    assert r.status == 400 and message in r.text


@pytest.mark.only_env("dev")
def test_dev_sign_in_is_remembered(client):
    """Signed in once, every later request stays signed in, whichever pod or worker answers.
    The cookie must not be HTTPS-only, or browsers drop it on this http:// site."""
    r = client.post("frontend", "/login", form={"name": "QA Tester", "phone": "9876543210"})
    assert r.status == 302
    assert "secure" not in r.headers.get("Set-Cookie", "").lower()
    codes = [client.get("frontend", "/").status for _ in range(10)]
    assert codes == [200] * 10
    assert client.get("frontend", "/logout").status == 302
    assert client.get("frontend", "/").status == 302


@pytest.mark.only_env("dev")
def test_dev_christmas_store(signed_in):
    html = signed_in.get("frontend", "/").text
    assert 'data-theme="christmas"' in html
    assert 'id="countdown"' in html


@pytest.mark.only_env("dev")
def test_dev_christmas_feasts(menu):
    feasts = [i for i in menu["items"] if i["category"] == "Christmas Feasts"]
    assert feasts, "no Christmas Feasts on the dev menu"
    for f in feasts:
        assert f["original_price"] > f["price"] and f["includes"]


@pytest.mark.only_env("dev")
def test_dev_gift_wrapped_order(client, menu):
    feast = next(i for i in menu["items"] if i["category"] == "Christmas Feasts")
    r = client.post("order", "/api/orders", json_body={
        "customer": "QA Tester", "address": "QA Lane 1", "items": [{"id": feast["id"]}],
        "gift_wrap": True, "gift_message": "Merry Christmas from QA",
    })
    assert r.status == 201 and r.json()["gift_message"] == "Merry Christmas from QA"


# ---------- acc and prod: open site, no Christmas ----------
@pytest.mark.only_env("acc", "prod")
def test_open_without_sign_in(client):
    assert client.get("frontend", "/").status == 200


@pytest.mark.only_env("acc", "prod")
def test_no_christmas(client, menu):
    html = client.get("frontend", "/").text
    assert 'data-theme="default"' in html
    assert 'id="countdown"' not in html
    assert not any(i["category"].startswith("Christmas") for i in menu["items"])
