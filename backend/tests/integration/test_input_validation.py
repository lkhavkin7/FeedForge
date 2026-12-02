"""17.3 input validation: strict bodies, bounds, bcrypt's 72-byte password limit."""
from __future__ import annotations

import pytest

LONG = "a1" * 40  # 80 bytes, over bcrypt's 72-byte limit


@pytest.fixture(autouse=True)
def _fast_auth(monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)


def _logged_in(client, email="validation@example.com"):
    assert client.post("/register", json={"email": email, "password": "Password1"}).status_code == 201
    assert client.post("/login", json={"email": email, "password": "Password1"}).status_code == 200


def test_unknown_field_is_rejected(client):
    body = {"email": "a@example.com", "password": "Password1", "role": "ADMIN"}
    assert client.post("/login", json=body).status_code == 422


def test_register_rejects_password_over_72_bytes(client):
    assert client.post("/register", json={"email": "long@example.com", "password": LONG}).status_code == 400


def test_login_with_overlong_password_is_a_plain_401(client):
    client.post("/register", json={"email": "login-long@example.com", "password": "Password1"})
    resp = client.post("/login", json={"email": "login-long@example.com", "password": LONG})
    assert resp.status_code == 401


def test_change_password_rejects_overlong_new_password(client):
    _logged_in(client)
    body = {"current_password": "Password1", "new_password": LONG}
    assert client.post("/account/change-password", json=body).status_code == 400


def test_change_password_overlong_current_password_is_400(client):
    _logged_in(client)
    body = {"current_password": LONG, "new_password": "Password2"}
    assert client.post("/account/change-password", json=body).status_code == 400


def test_change_email_overlong_current_password_is_400(client):
    _logged_in(client)
    body = {"current_password": LONG, "new_email": "new@example.com"}
    assert client.post("/account/change-email", json=body).status_code == 400


def test_preferences_rejects_too_many_sectors(client):
    _logged_in(client)
    assert client.patch("/account/preferences", json={"sectors": ["TECHNOLOGY"] * 8}).status_code == 422
