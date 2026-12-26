"""Dev-only AI menu assistant: live catalogue + local Ollama inference."""
import json
import os
import threading
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4096
MENU_URL = os.getenv("MENU_URL", "http://menu-service-dev/api/menu")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3:1.7b")
INFERENCE_LOCK = threading.Lock()


def fetch_menu():
    with urlopen(MENU_URL, timeout=5) as res:
        data = json.load(res)
    if data.get("environment") != "dev" or not isinstance(data.get("items"), list):
        raise ValueError("Expected the dev menu")
    return data["items"]


def eligible_dishes(items, budget, diet):
    # Price and dietary requirements are enforced in code before and after inference.
    # The seasonal category mixes main courses with sweets. The catalogue has
    # no meal-type flag yet, so explicitly allow its three main-course IDs.
    seasonal_main_ids = {102, 103, 104}
    return [i for i in items if i["price"] <= budget
            and (diet == "any" or i["veg"])
            and i["category"] not in ("Drinks", "Desserts")
            and (i["category"] not in ("Christmas Specials", "New Year Specials") or i["id"] in seasonal_main_ids)]


def ask_ollama(candidates, budget, diet):
    shortlist = [{k: i[k] for k in ("id", "name", "price", "veg", "category",
                                    "rating", "prep_minutes")} for i in candidates]
    ids = [i["id"] for i in candidates]
    schema = {"type": "object", "properties": {
        "item_id": {"type": "integer", "enum": ids}},
        "required": ["item_id"], "additionalProperties": False}
    prompt = ("Choose exactly one satisfying meal from the available menu. "
              "Prefer a highly rated main dish, and balance preparation time. "
              "Never invent a dish or price. Return only the item_id in JSON. "
              f"Maximum item price: INR {budget}; diet: {diet}. "
              "Available menu: " + json.dumps(shortlist, ensure_ascii=False))
    body = {"model": MODEL, "prompt": prompt, "stream": False, "think": False,
            "format": schema, "keep_alive": 0,
            "options": {"num_ctx": 2048, "num_predict": 48, "temperature": 0}}
    req = Request(OLLAMA_URL.rstrip("/") + "/api/generate",
                  data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=40) as res:
        output = json.load(res)
    if not output.get("done"):
        raise ValueError("Incomplete model output")
    choice = json.loads(output["response"])
    if not isinstance(choice, dict) or type(choice.get("item_id")) is not int:
        raise ValueError("Invalid model output")
    return choice["item_id"], output


@app.get("/ai")
@app.get("/ai/")
def index():
    return render_template("index.html", model=MODEL)


@app.get("/healthz")
def health():
    return jsonify(status="ok")


@app.post("/ai/recommend")
def recommend():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Send a JSON object."), 400
    budget, diet = data.get("budget"), data.get("diet")
    if type(budget) is not int or not 1 <= budget <= 5000 or diet not in ("veg", "any"):
        return jsonify(error="Enter a whole-rupee budget from 1 to 5000 and select a diet."), 400
    if not INFERENCE_LOCK.acquire(blocking=False):
        return jsonify(error="The local AI is busy. Try again shortly."), 429
    try:
        try:
            candidates = eligible_dishes(fetch_menu(), budget, diet)
        except (URLError, OSError, ValueError, TypeError, KeyError):
            return jsonify(error="The dev menu is unavailable. Try again shortly."), 503
        if not candidates:
            return jsonify(error="No eligible meals fit those preferences."), 422
        started = time.monotonic()
        try:
            item_id, output = ask_ollama(candidates, budget, diet)
        except (URLError, OSError):
            return jsonify(error="Ollama is unavailable. Make sure it is running on the Mac."), 503
        except (ValueError, TypeError, KeyError):
            return jsonify(error="The AI returned an invalid answer. Please retry."), 502
        # Resolve only against the filtered live catalogue; NEVER trust model-supplied prices.
        item = next((i for i in candidates if i["id"] == item_id), None)
        if item is None:
            return jsonify(error="The AI chose an unavailable dish. Please retry."), 502
        generated = output.get("eval_count", 0)
        duration = output.get("eval_duration", 0)
        return jsonify(
            dish={k: item[k] for k in ("id", "name", "price", "veg", "emoji", "category", "description", "rating", "prep_minutes")},
            eligible_count=len(candidates), model=MODEL,
            latency_seconds=round(time.monotonic() - started, 2),
            generated_tokens=generated,
            tokens_per_second=round(generated * 1e9 / duration, 1) if duration else None)
    finally:
        INFERENCE_LOCK.release()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
