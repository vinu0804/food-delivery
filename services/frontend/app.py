"""frontend: serves the web UI. The browser calls /api/menu and /api/orders
via relative paths, so the Ingress routes them to the backend services."""
import os
import re
import secrets

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

APP_ENV = os.getenv("APP_ENV", "local")
# The Christmas design is shown in the dev environment only
THEME = "christmas" if APP_ENV == "dev" else "default"
# When "true", visitors must sign in (demo sign-in: name + mobile, no password) before seeing the site
LOGIN_REQUIRED = os.getenv("LOGIN_REQUIRED", "false").lower() == "true"

app = Flask(__name__)
# Signs the session cookie. Set SECRET_KEY to keep sign-ins across pod restarts; otherwise a random key is used.
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # HTTPS-only sign-in cookie. Turn on (SESSION_COOKIE_SECURE=true in the environment's ConfigMap)
    # only where the site is served over HTTPS: browsers drop Secure cookies on http:// sites,
    # so enabling it on a plain-HTTP environment makes sign-in fail silently.
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
)

OPEN_ENDPOINTS = {"login", "logout", "healthz", "ready", "static"}
PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def theme_media(kinds):
    """URL of the first hero file found in static/<theme>/, cache-busted by its mtime."""
    folder = os.path.join(app.static_folder, THEME)
    for name in kinds:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return url_for("static", filename=f"{THEME}/{name}", v=int(os.path.getmtime(path)))
    return None


def scene():
    return {
        "hero_image": theme_media(("hero.jpg", "hero.jpeg", "hero.webp", "hero.png")),
        "hero_image_4k": theme_media(("hero-4k.jpg", "hero-4k.webp")),
        "hero_video": theme_media(("hero.mp4", "hero.webm")),
        "santa_image": theme_media(("santa.png", "santa.webp")),
    }


@app.before_request
def require_login():
    if LOGIN_REQUIRED and request.endpoint not in OPEN_ENDPOINTS and "user" not in session:
        return redirect(url_for("login"))
    return None


@app.get("/")
def index():
    return render_template("index.html", app_env=APP_ENV, theme=THEME,
                           user=session.get("user"), **scene())


@app.route("/login", methods=["GET", "POST"])
def login():
    error, form = None, {"name": "", "phone": ""}
    if request.method == "POST":
        name = " ".join(request.form.get("name", "").split())[:40]
        phone = re.sub(r"\D", "", request.form.get("phone", ""))[-10:]
        form = {"name": name, "phone": phone}
        if len(name) < 2:
            error = "Enter your name (at least 2 letters)."
        elif not PHONE_RE.match(phone):
            error = "Enter a 10-digit mobile number starting with 6, 7, 8 or 9."
        else:
            session.clear()
            session["user"] = {"name": name, "phone": phone}
            return redirect(url_for("index"))
    elif "user" in session:
        return redirect(url_for("index"))
    return render_template("login.html", app_env=APP_ENV, theme=THEME, error=error, form=form,
                           **scene()), (400 if error else 200)


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/config.json")
def config():
    return jsonify({"environment": APP_ENV, "theme": THEME})


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.get("/ready")
def ready():
    return jsonify({"status": "ready"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
