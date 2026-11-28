import pytest

REQUIRED = {"id", "name", "description", "price", "category", "emoji", "veg", "rating", "prep_minutes", "popular"}


@pytest.fixture
def client_for(load_service):
    return lambda env: load_service("menu-service", APP_ENV=env).app.test_client()


@pytest.mark.parametrize("env", ["dev", "acc", "prod"])
def test_health_and_ready(client_for, env):
    c = client_for(env)
    assert c.get("/healthz").status_code == 200
    assert c.get("/ready").json["status"] == "ready"


@pytest.mark.parametrize("env", ["dev", "acc", "prod"])
def test_every_item_is_complete_and_valid(client_for, env):
    items = client_for(env).get("/api/menu").json["items"]
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)), "menu ids must be unique"
    for item in items:
        assert REQUIRED <= item.keys(), f"{item.get('name')} is missing fields"
        assert item["price"] > 0
        assert 0 <= item["rating"] <= 5
        assert isinstance(item["veg"], bool)


@pytest.mark.parametrize("env,expected_currency", [("dev", "INR"), ("acc", "INR"), ("prod", "INR")])
def test_menu_reports_environment(client_for, env, expected_currency):
    body = client_for(env).get("/api/menu").json
    assert body["environment"] == env
    assert body["currency"] == expected_currency


def test_dev_has_christmas_feasts_and_specials(client_for):
    categories = {i["category"] for i in client_for("dev").get("/api/menu").json["items"]}
    assert {"Christmas Feasts", "Christmas Specials"} <= categories


@pytest.mark.parametrize("env", ["acc", "prod"])
def test_acc_and_prod_have_no_christmas_items(client_for, env):
    body = client_for(env).get("/api/menu").json
    assert body["theme"] == "default"
    assert not any(i["category"].startswith("Christmas") for i in body["items"])
    assert len(body["items"]) == 13


def test_feast_savings_match_the_dishes_they_include(client_for):
    items = client_for("dev").get("/api/menu").json["items"]
    prices = {i["name"]: i["price"] for i in items}
    feasts = [i for i in items if i["category"] == "Christmas Feasts"]
    assert len(feasts) == 3
    for feast in feasts:
        separately = 0
        for line in feast["includes"]:
            qty, name = line.split(" × ", 1)
            separately += int(qty) * prices[name]
        assert feast["original_price"] == separately, feast["name"]
        assert feast["price"] < feast["original_price"], f"{feast['name']} must cost less than its dishes"


def test_single_item_and_unknown_item(client_for):
    c = client_for("dev")
    assert c.get("/api/menu/101").json["name"] == "Kerala Plum Cake"
    missing = c.get("/api/menu/9999")
    assert missing.status_code == 404
    assert missing.json["error"] == "not_found"
