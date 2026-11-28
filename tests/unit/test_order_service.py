import re
from datetime import datetime, timedelta, timezone

import pytest


@pytest.fixture
def client(load_service):
    return load_service("order-service", APP_ENV="dev").app.test_client()


def test_valid_order_is_confirmed(client):
    r = client.post("/api/orders", json={"customer": "Vinu", "address": "12 MG Road", "items": [{"id": 1, "quantity": 2}]})
    assert r.status_code == 201
    order = r.json
    assert re.fullmatch(r"ORD-[0-9A-F]{10}", order["order_id"])
    assert order["status"] == "CONFIRMED"
    assert order["items"] == [{"id": 1, "quantity": 2}]
    eta = datetime.fromisoformat(order["estimated_delivery"]) - datetime.now(timezone.utc)
    assert timedelta(minutes=30) < eta <= timedelta(minutes=35)


def test_quantity_defaults_to_one(client):
    assert client.post("/api/orders", json={"items": [{"id": 3}]}).json["items"] == [{"id": 3, "quantity": 1}]


def test_order_can_be_fetched_and_listed(client):
    order_id = client.post("/api/orders", json={"items": [{"id": 1}]}).json["order_id"]
    assert client.get(f"/api/orders/{order_id}").json["order_id"] == order_id
    assert client.get("/api/orders").json["count"] >= 1
    assert client.get("/api/orders/ORD-UNKNOWN").status_code == 404


@pytest.mark.parametrize("payload,message", [
    ({}, "'items' must be a non-empty list"),
    ({"items": []}, "'items' must be a non-empty list"),
    ({"items": ["pizza"]}, "Each item must be an object"),
    ({"items": [{"id": "1"}]}, "Each item needs an integer 'id'"),
    ({"items": [{"id": 1, "quantity": 0}]}, "'quantity' must be an integer between 1 and 50"),
    ({"items": [{"id": 1, "quantity": 51}]}, "'quantity' must be an integer between 1 and 50"),
    ({"items": [{"id": 1}], "gift_wrap": "yes"}, "'gift_wrap' must be true or false"),
    ({"items": [{"id": 1}], "gift_wrap": True, "gift_message": "x" * 141}, "'gift_message' can be at most 140 characters"),
])
def test_invalid_orders_are_rejected(client, payload, message):
    r = client.post("/api/orders", json=payload)
    assert r.status_code == 400
    assert r.json["message"] == message


def test_gift_wrap_with_message(client):
    r = client.post("/api/orders", json={"items": [{"id": 201}], "gift_wrap": True, "gift_message": "  Merry Christmas!  "})
    assert r.json["gift_wrap"] is True
    assert r.json["gift_message"] == "Merry Christmas!"


def test_gift_message_is_dropped_without_gift_wrap(client):
    r = client.post("/api/orders", json={"items": [{"id": 1}], "gift_message": "ignored"})
    assert r.json["gift_wrap"] is False
    assert r.json["gift_message"] == ""


def test_health_and_ready(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/ready").status_code == 200
