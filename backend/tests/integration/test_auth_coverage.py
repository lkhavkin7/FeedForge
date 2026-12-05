"""Every route is either on the public allowlist or rejects an anonymous
request. A new route that forgets its auth dependency fails this file."""
from __future__ import annotations

import re

import pytest

from app.main import app
from app.security.rate_limit import limiter

# Routes that are public on purpose. Anything not listed here must require login.
PUBLIC = {
    ("GET", "/health"),
    ("POST", "/api/v1/register"),
    ("POST", "/api/v1/login"),
    ("POST", "/api/v1/logout"),
}

METHODS = {"get", "post", "put", "patch", "delete"}



def _operations() -> list[tuple[str, str]]:
    """(METHOD, path) for every route, read from the OpenAPI schema so this
    doesn't depend on FastAPI's internal route objects."""
    ops = []
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method in METHODS:
                ops.append((method.upper(), path))
    return ops


def _url(path: str) -> str:
    # Absolute URL, because the test client prepends /api/v1 to relative ones.
    return "http://testserver" + re.sub(r"\{[^}]+\}", "1", path)


def _send(client, method: str, path: str):
    body = {} if method in {"POST", "PUT", "PATCH"} else None
    return client.request(method, _url(path), json=body)


PROTECTED = [op for op in _operations() if op not in PUBLIC]
ADMIN = [op for op in PROTECTED if op[1].startswith("/api/v1/admin")]


@pytest.fixture(autouse=True)
def _fresh_limiter():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture(autouse=True)
def _fast_auth(monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

@pytest.mark.parametrize("method,path", PROTECTED, ids=[f"{m} {p}" for m, p in PROTECTED])
def test_anonymous_request_is_rejected(client, method, path):
    client.cookies.clear()
    assert _send(client, method, path).status_code == 401


def test_public_allowlist_has_no_stale_entries():
    # If a public route is renamed or removed, the allowlist must change too.
    assert PUBLIC <= set(_operations())


def test_admin_routes_reject_a_normal_user(client):
    client.cookies.clear()
    creds = {"email": "authcov@example.com", "password": "Password1"}
    assert client.post("/register", json=creds).status_code == 201
    assert client.post("/login", json=creds).status_code == 200  # cookie is now set
    assert ADMIN, "no admin routes found, the path filter is wrong"
    for method, path in ADMIN:
        assert _send(client, method, path).status_code == 403, f"{method} {path}"