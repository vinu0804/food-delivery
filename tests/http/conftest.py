"""Lightweight end-to-end tests over HTTP (no browser) against a running QuickBite stack.

  EXPECT_ENV    which environment's behaviour to expect: dev | acc | prod (default acc)
  BASE_URL      the site (default http://localhost:8088). Through the Ingress, /api/* reaches the
                backend services, so BASE_URL alone is enough.
  FRONTEND_URL, MENU_URL, ORDER_URL
                override per service (the QA pods talk to the Services directly, without the Ingress)
"""
import http.cookiejar
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import pytest

EXPECT_ENV = os.getenv("EXPECT_ENV", "acc")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8088").rstrip("/")
URLS = {
    "frontend": os.getenv("FRONTEND_URL", BASE_URL).rstrip("/"),
    "menu": os.getenv("MENU_URL", BASE_URL).rstrip("/"),
    "order": os.getenv("ORDER_URL", BASE_URL).rstrip("/"),
}


def pytest_report_header(config):
    return f"QuickBite HTTP tests: EXPECT_ENV={EXPECT_ENV} " + " ".join(f"{k}={v}" for k, v in URLS.items())


def pytest_configure(config):
    config.addinivalue_line("markers", "only_env(*envs): run the test only for these environments")


def pytest_collection_modifyitems(config, items):
    for item in items:
        only = item.get_closest_marker("only_env")
        if only and EXPECT_ENV not in only.args:
            item.add_marker(pytest.mark.skip(reason=f"only for {', '.join(only.args)}"))


class Response:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.text = status, headers, body

    def json(self):
        return json.loads(self.text)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    """A tiny browser stand-in: keeps cookies like a browser would (Secure cookies are not sent over
    http://), and does not follow redirects, so tests can check them."""

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, service, path, json_body=None, form=None):
        data, headers = None, {}
        if form is not None:
            data, headers["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
        elif json_body is not None:
            data, headers["Content-Type"] = json.dumps(json_body).encode(), "application/json"
        req = urllib.request.Request(URLS[service] + path, data=data, headers=headers)
        try:
            with self.opener.open(req, timeout=10) as r:
                return Response(r.status, r.headers, r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            return Response(e.code, e.headers, e.read().decode("utf-8", "replace"))

    def get(self, service, path):
        return self.request(service, path)

    def post(self, service, path, json_body=None, form=None):
        return self.request(service, path, json_body=json_body, form=form)


@pytest.fixture
def env():
    return EXPECT_ENV


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def signed_in(client):
    """A client that has signed in when the environment requires it."""
    first = client.get("frontend", "/")
    if first.status == 302 and first.headers.get("Location", "").endswith("/login"):
        r = client.post("frontend", "/login", form={"name": "QA Tester", "phone": "9876543210"})
        assert r.status == 302, f"sign-in was not accepted (HTTP {r.status})"
    return client


@pytest.fixture
def menu(client):
    r = client.get("menu", "/api/menu")
    assert r.status == 200
    return r.json()
