"""menu-service: serves the food catalogue at /api/menu. Prices are in INR."""
import os

from flask import Flask, abort, jsonify

APP_ENV = os.getenv("APP_ENV", "local")
# Christmas specials are served in the dev environment only
THEME = "christmas" if APP_ENV == "dev" else "default"
SERVICE_NAME = "menu-service"

app = Flask(__name__)


def item(id, name, description, price, category, emoji, veg, rating, prep_minutes, popular=False):
    return {
        "id": id, "name": name, "description": description, "price": price,
        "category": category, "emoji": emoji, "veg": veg, "rating": rating,
        "prep_minutes": prep_minutes, "popular": popular,
    }


MENU = [
    item(1, "Hyderabadi Chicken Biryani", "Dum-cooked basmati, saffron, fried onions, raita on the side", 349, "Biryani", "🍛", False, 4.7, 30, True),
    item(2, "Paneer Butter Masala", "Soft paneer in a tomato-cashew gravy, finished with cream", 279, "Curries", "🍲", True, 4.6, 25, True),
    item(3, "Masala Dosa", "Crisp rice crêpe, spiced potato filling, sambar and coconut chutney", 149, "South Indian", "🫓", True, 4.8, 15, True),
    item(4, "Idli Sambar", "Four steamed rice cakes with lentil sambar and two chutneys", 119, "South Indian", "🍚", True, 4.5, 10),
    item(5, "Tandoori Chicken", "Half chicken in yoghurt and Kashmiri chilli, charred in the tandoor", 399, "Tandoor", "🍗", False, 4.6, 35),
    item(6, "Paneer Tikka Wrap", "Grilled paneer, mint chutney, pickled onions in a rumali roti", 189, "Rolls & Wraps", "🌯", True, 4.2, 15),
    item(7, "Margherita Pizza", "Tomato, fresh mozzarella and basil on a hand-stretched base", 299, "Pizza", "🍕", True, 4.4, 25),
    item(8, "Classic Chicken Burger", "Crumb-fried chicken, cheddar, pickles, brioche bun", 229, "Burgers", "🍔", False, 4.3, 15),
    item(9, "Veg Hakka Noodles", "Wok-tossed noodles, cabbage, carrot, spring onion, soy", 199, "Chinese", "🍜", True, 4.1, 20),
    item(10, "Salmon Sushi Set", "Eight pieces of salmon nigiri and maki with pickled ginger", 549, "Sushi", "🍣", False, 4.5, 20),
    item(11, "Mango Lassi", "Alphonso mango, thick curd, a pinch of cardamom", 99, "Drinks", "🥭", True, 4.7, 5),
    item(12, "Gulab Jamun", "Two warm khoya dumplings in rose-cardamom syrup", 89, "Desserts", "🍮", True, 4.6, 5),
    item(13, "Chocolate Brownie", "Warm fudge brownie with a scoop of vanilla ice cream", 149, "Desserts", "🍫", True, 4.4, 5),
]


# Seasonal dishes, served in the dev environment only
CHRISTMAS_SPECIALS = [
    item(101, "Kerala Plum Cake", "Rum-soaked dried fruit, warm spices, caramelised sugar. 500 g loaf", 449, "Christmas Specials", "🍰", True, 4.9, 5, True),
    item(102, "Appam with Chicken Stew", "Lacy rice appams with a mild coconut-milk stew, the classic Christmas breakfast", 299, "Christmas Specials", "🥘", False, 4.8, 25, True),
    item(103, "Appam with Vegetable Stew", "Lacy rice appams with potato, carrot and peas in coconut milk", 249, "Christmas Specials", "🥥", True, 4.7, 20),
    item(104, "Roast Chicken Platter", "Herb-roasted chicken, garlic potatoes, buttered greens, pan gravy", 599, "Christmas Specials", "🍗", False, 4.6, 40),
    item(105, "Kulkul and Rose Cookies", "Goan Christmas sweets: crisp kulkuls and rose cookies, 250 g box", 199, "Christmas Specials", "🍪", True, 4.7, 5),
]




def combo(id, name, description, price, emoji, veg, includes, rating=4.8, prep_minutes=35):
    """A bundle of dishes at one price; original_price is what the dishes cost separately."""
    catalogue = {i["id"]: i for i in CHRISTMAS_SPECIALS + MENU}
    original = sum(catalogue[dish_id]["price"] * qty for dish_id, qty in includes)
    entry = item(id, name, description, price, "Christmas Feasts", emoji, veg, rating, prep_minutes, popular=True)
    entry["original_price"] = original
    entry["includes"] = [f"{qty} × {catalogue[dish_id]['name']}" for dish_id, qty in includes]
    return entry


# Christmas Feast combos (dev only): fixed-price bundles built from dishes on the menu
CHRISTMAS_FEASTS = [
    combo(201, "Christmas Feast for 2", "Appam with chicken stew for two, a Kerala plum cake and two mango lassis",
          999, "🍽️", False, [(102, 2), (101, 1), (11, 2)]),
    combo(202, "Family Christmas Feast", "Serves 4: roast chicken platter, biryani, appam with vegetable stew, plum cake and Goan sweets",
          1699, "🎄", False, [(104, 1), (1, 1), (103, 2), (101, 1), (105, 1)], prep_minutes=45),
    combo(203, "Veg Christmas Feast for 2", "Appam with vegetable stew for two, paneer butter masala, gulab jamun and a plum cake",
          1149, "🥥", True, [(103, 2), (2, 1), (12, 2), (101, 1)]),
]


def current_menu():
    return (CHRISTMAS_FEASTS + CHRISTMAS_SPECIALS + MENU) if THEME == "christmas" else MENU


@app.get("/api/menu")
def list_menu():
    return jsonify({"environment": APP_ENV, "service": SERVICE_NAME, "theme": THEME,
                    "currency": "INR", "items": current_menu()})


@app.get("/api/menu/<int:item_id>")
def get_item(item_id: int):
    found = next((i for i in current_menu() if i["id"] == item_id), None)
    if found is None:
        abort(404, description=f"Menu item {item_id} not found")
    return jsonify(found)


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.get("/ready")
def ready():
    return jsonify({"status": "ready", "items": len(current_menu())})


@app.errorhandler(404)
def not_found(err):
    return jsonify({"error": "not_found", "message": err.description}), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
