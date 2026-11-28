"""order-service: accepts orders at /api/orders and returns an order ID and status.

Orders are kept in memory per pod. That is fine for a demo; with several
replicas, GET /api/orders/<id> only finds orders placed on the same pod.
Swap ORDERS for Redis/Postgres before treating this as a real system.

Memory guard: the dict is capped at MAX_ORDERS entries (oldest evicted first)
and entries older than ORDER_TTL_HOURS are pruned on each POST, so the pod
does not grow without bound during long-running demo sessions.
"""
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone

from flask import Flask, jsonify, request

APP_ENV = os.getenv("APP_ENV", "local")
SERVICE_NAME = "order-service"
POD_NAME = os.getenv("POD_NAME", "unknown")

# In-memory order store: capped to prevent unbounded growth in long demo sessions.
MAX_ORDERS = int(os.getenv("MAX_ORDERS", "500"))
ORDER_TTL_HOURS = int(os.getenv("ORDER_TTL_HOURS", "4"))

app = Flask(__name__)

ORDERS: dict[str, dict] = {}
_lock = threading.Lock()


def _evict_old_orders():
    """Remove orders older than ORDER_TTL_HOURS and evict the oldest if over MAX_ORDERS.
    Must be called with _lock already held.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ORDER_TTL_HOURS)
    stale = [oid for oid, o in ORDERS.items()
             if datetime.fromisoformat(o["created_at"]) < cutoff]
    for oid in stale:
        del ORDERS[oid]
    # If still over the cap, drop the oldest entries first.
    while len(ORDERS) >= MAX_ORDERS:
        oldest = min(ORDERS, key=lambda oid: ORDERS[oid]["created_at"])
        del ORDERS[oldest]


def _validate(payload):
    if not isinstance(payload, dict):
        return "Body must be a JSON object"
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        return "'items' must be a non-empty list"
    for item in items:
        if not isinstance(item, dict):
            return "Each item must be an object"
        if not isinstance(item.get("id"), int):
            return "Each item needs an integer 'id'"
        qty = item.get("quantity", 1)
        if not isinstance(qty, int) or not 1 <= qty <= 50:
            return "'quantity' must be an integer between 1 and 50"
    if "gift_wrap" in payload and not isinstance(payload["gift_wrap"], bool):
        return "'gift_wrap' must be true or false"
    if len(str(payload.get("gift_message", ""))) > 140:
        return "'gift_message' can be at most 140 characters"
    return None


@app.post("/api/orders")
def create_order():
    payload = request.get_json(silent=True)
    error = _validate(payload)
    if error:
        return jsonify({"error": "invalid_request", "message": error}), 400

    now = datetime.now(timezone.utc)
    order = {
        "order_id": f"ORD-{uuid.uuid4().hex[:10].upper()}",
        "status": "CONFIRMED",
        "items": [{"id": i["id"], "quantity": i.get("quantity", 1)} for i in payload["items"]],
        "customer": str(payload.get("customer", "guest"))[:80],
        "address": str(payload.get("address", ""))[:200],
        "gift_wrap": bool(payload.get("gift_wrap", False)),
        "gift_message": str(payload.get("gift_message", "")).strip()[:140] if payload.get("gift_wrap") else "",
        "created_at": now.isoformat(),
        "estimated_delivery": (now + timedelta(minutes=35)).isoformat(),
        "environment": APP_ENV,
        "handled_by": POD_NAME,
    }
    with _lock:
        _evict_old_orders()
        ORDERS[order["order_id"]] = order
    return jsonify(order), 201


@app.get("/api/orders/<order_id>")
def get_order(order_id: str):
    with _lock:
        order = ORDERS.get(order_id)
    if order is None:
        return jsonify({"error": "not_found", "message": f"Order {order_id} not found on this pod"}), 404
    return jsonify(order)


@app.get("/api/orders")
def list_orders():
    with _lock:
        orders = list(ORDERS.values())
    return jsonify({"environment": APP_ENV, "count": len(orders), "orders": orders})


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.get("/ready")
def ready():
    return jsonify({"status": "ready"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
