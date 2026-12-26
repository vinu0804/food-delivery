import pytest


@pytest.fixture
def dev(load_service):
    return load_service("frontend", APP_ENV="dev", LOGIN_REQUIRED="true").app.test_client()


@pytest.fixture
def acc(load_service):
    return load_service("frontend", APP_ENV="acc", LOGIN_REQUIRED="false").app.test_client()


def sign_in(client, name="Vinu Mohandas", phone="98765 43210"):
    return client.post("/login", data={"name": name, "phone": phone})


# ---- dev: sign-in required, New Year design ----
def test_dev_redirects_to_login(dev):
    r = dev.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")


@pytest.mark.parametrize("path", ["/healthz", "/ready", "/login"])
def test_dev_probes_and_login_are_open(dev, path):
    assert dev.get(path).status_code == 200


@pytest.mark.parametrize("name,phone,error", [
    ("V", "9876543210", "Enter your name"),
    ("Vinu", "12345", "10-digit mobile number"),
    ("Vinu", "5876543210", "10-digit mobile number"),
])
def test_dev_login_validation(dev, name, phone, error):
    r = sign_in(dev, name, phone)
    assert r.status_code == 400
    assert error in r.get_data(as_text=True)


def test_dev_sign_in_shows_newyear_landing(dev):
    r = sign_in(dev)
    assert r.status_code == 302 and r.headers["Location"].endswith("/")
    page = dev.get("/").get_data(as_text=True)
    assert 'data-theme="newyear"' in page
    assert 'id="countdown"' in page
    assert "Hi, Vinu" in page
    assert '"phone": "9876543210"' in page            # checkout is pre-filled


def test_dev_sign_out(dev):
    sign_in(dev)
    assert dev.get("/logout").headers["Location"].endswith("/login")
    assert dev.get("/").status_code == 302


def test_dev_config(dev):
    assert dev.get("/config.json").status_code == 302    # behind sign-in
    sign_in(dev)
    assert dev.get("/config.json").json == {"environment": "dev", "theme": "newyear"}


# ---- acc: open, normal design ----
def test_acc_is_open_with_normal_design(acc):
    r = acc.get("/")
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert 'data-theme="default"' in page
    assert 'id="countdown"' not in page
    assert "Hot food at your door" in page
    assert acc.get("/config.json").json == {"environment": "acc", "theme": "default"}


# ---- sign-in must work whichever worker process or pod answers ----
def test_sign_in_works_across_workers_with_a_shared_key(load_service):
    worker_a = load_service("frontend", APP_ENV="dev", LOGIN_REQUIRED="true", SECRET_KEY="shared-test-key").app
    worker_b = load_service("frontend", APP_ENV="dev", LOGIN_REQUIRED="true", SECRET_KEY="shared-test-key").app
    a = worker_a.test_client()
    sign_in(a)
    b = worker_b.test_client()
    b.set_cookie("session", a.get_cookie("session").value, domain="localhost")
    assert b.get("/").status_code == 200


def test_frontend_image_loads_the_app_once_for_all_workers():
    from conftest import ROOT
    cmd = [line for line in (ROOT / "services/frontend/Dockerfile").read_text().splitlines() if line.startswith("CMD")]
    assert cmd and "--preload" in cmd[0], "gunicorn must use --preload so all workers share one session key"


# ---- the sign-in cookie must be usable on the site's scheme ----
# Flask's test client ignores the "Secure" flag, so check the Set-Cookie header the way a browser would:
# a Secure cookie is dropped on plain-HTTP sites (all local environments), which silently breaks sign-in.
@pytest.mark.parametrize("env", ["dev", "acc", "prod"])
def test_sign_in_cookie_works_over_plain_http_by_default(load_service, env):
    client = load_service("frontend", APP_ENV=env, LOGIN_REQUIRED="true").app.test_client()
    header = sign_in(client).headers.get("Set-Cookie", "")
    assert header.startswith("session=")
    assert "Secure" not in header, "Secure cookies are dropped on http:// sites; set SESSION_COOKIE_SECURE only behind HTTPS"
    assert "HttpOnly" in header and "SameSite=Lax" in header


def test_sign_in_cookie_is_https_only_when_enabled(load_service):
    client = load_service("frontend", APP_ENV="prod", LOGIN_REQUIRED="true", SESSION_COOKIE_SECURE="true").app.test_client()
    assert "Secure" in sign_in(client).headers.get("Set-Cookie", "")

def test_ai_navigation_is_dev_only(load_service):
    dev_app = load_service("frontend", APP_ENV="dev", LOGIN_REQUIRED="false").app
    page = dev_app.test_client().get("/").get_data(as_text=True)
    assert 'id="ask-ai" href="/ai"' in page
    for env in ("acc", "prod"):
        app = load_service("frontend", APP_ENV=env, LOGIN_REQUIRED="false").app
        assert 'id="ask-ai"' not in app.test_client().get("/").get_data(as_text=True)

def test_new_year_art_and_2027_countdown_are_dev_only(load_service):
    dev = load_service("frontend", APP_ENV="dev", LOGIN_REQUIRED="false").app.test_client()
    page = dev.get("/").get_data(as_text=True)
    assert "NEW YEAR CELEBRATION" in page
    assert "2027-01-01T00:00:00+05:30" in page
    assert "ny-scene" in page
    asset = dev.get("/static/newyear/hero.webp")
    assert asset.status_code == 200 and asset.mimetype == "image/webp"
    assert 'id="ask-ai"' in page
    assert "Welcome 2027" in dev.get("/login").get_data(as_text=True)
    acc = load_service("frontend", APP_ENV="acc", LOGIN_REQUIRED="false").app.test_client()
    page = acc.get("/").get_data(as_text=True)
    assert 'data-theme="default"' in page
    assert 'class="ny-scene"' not in page
