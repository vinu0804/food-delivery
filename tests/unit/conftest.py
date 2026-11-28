"""Load a service's Flask app with chosen environment variables.

Each service reads its settings (APP_ENV, LOGIN_REQUIRED, ...) when the module is imported,
so every test gets a freshly imported copy configured for the environment it checks.
"""
import importlib.util
import itertools
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_counter = itertools.count()


@pytest.fixture
def load_service(monkeypatch):
    def _load(service, **env):
        for key in ("APP_ENV", "LOGIN_REQUIRED", "SECRET_KEY", "SESSION_COOKIE_SECURE"):
            monkeypatch.delenv(key, raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        path = ROOT / "services" / service / "app.py"
        spec = importlib.util.spec_from_file_location(f"svc_{service.replace('-', '_')}_{next(_counter)}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.app.root_path = str(path.parent)          # templates/ and static/ live next to app.py
        module.app.config["TESTING"] = True
        return module
    return _load
