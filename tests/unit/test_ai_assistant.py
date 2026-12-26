import pytest


@pytest.fixture
def ai(load_service, monkeypatch):
    module = load_service("ai-assistant")
    items = [
        {"id": 1, "name": "Paneer wrap", "price": 180, "veg": True, "category": "Rolls", "rating": 4.5,
         "prep_minutes": 12, "emoji": "🌯", "description": "Paneer in a wrap"},
        {"id": 2, "name": "Chicken biryani", "price": 250, "veg": False, "category": "Biryani", "rating": 4.8,
         "prep_minutes": 25, "emoji": "🍛", "description": "Rice and chicken"},
        {"id": 3, "name": "Veg pulao", "price": 150, "veg": True, "category": "Rice", "rating": 4.2,
         "prep_minutes": 15, "emoji": "🍚", "description": "Vegetables and rice"},
    ]
    monkeypatch.setattr(module, "fetch_menu", lambda: items)
    return module


def test_preview_page(ai):
    assert ai.app.test_client().get("/ai").status_code == 200


def test_filters_and_validates_live_catalogue(ai, monkeypatch):
    def mock_model(candidates, budget, diet):
        assert [i["id"] for i in candidates] == [1, 3]
        return 3, {"eval_count": 12, "eval_duration": 1000000000}
    monkeypatch.setattr(ai, "ask_ollama", mock_model)
    res = ai.app.test_client().post("/ai/recommend", json={"budget": 200, "diet": "veg"})
    assert res.status_code == 200
    assert res.json["dish"]["name"] == "Veg pulao"
    assert res.json["dish"]["price"] == 150


def test_invalid_model_choice_is_rejected(ai, monkeypatch):
    monkeypatch.setattr(ai, "ask_ollama", lambda *args: (2, {}))
    assert ai.app.test_client().post("/ai/recommend", json={"budget": 200, "diet": "veg"}).status_code == 502


def test_no_eligible_dishes(ai, monkeypatch):
    def should_not_call(*args):
        pytest.fail("Model should not be called for an empty shortlist")
    monkeypatch.setattr(ai, "ask_ollama", should_not_call)
    assert ai.app.test_client().post("/ai/recommend", json={"budget": 1, "diet": "veg"}).status_code == 422


@pytest.mark.parametrize("body", [{"budget": -1,"diet": "veg"}, {"budget": True,"diet": "veg"},
                                 {"budget": 200,"diet": "unknown"}, {"budget": "200","diet": "veg"}])
def test_invalid_input(ai, body):
    assert ai.app.test_client().post("/ai/recommend", json=body).status_code == 400

def test_actual_dev_menu_filters_drinks_and_seasonal_sweets(ai, load_service):
    menu = load_service("menu-service", APP_ENV="dev").current_menu()
    dishes = ai.eligible_dishes(menu, 200, "veg")
    assert {i["id"] for i in dishes} == {3, 4, 6, 9}
    assert all(i["veg"] and i["price"] <= 200 for i in dishes)

def test_back_to_dev_home(ai):
    page = ai.app.test_client().get("/ai").get_data(as_text=True)
    assert 'id="back-home"' in page
    assert 'href="http://dev.food-delivery.local/"' in page
