"""Regression stub: pins the full register -> login -> use session -> logout
happy path. Extend this test, don't replace it, if the login flow changes.
"""
from __future__ import annotations

import pytest


@pytest.mark.regression
def test_full_login_lifecycle_regression(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

    register_resp = client.post("/register", json={"email": "regression-login@example.com", "password": "Password1"})
    assert register_resp.status_code == 201

    login_resp = client.post("/login", json={"email": "regression-login@example.com", "password": "Password1"})
    assert login_resp.status_code == 200
    assert client.cookies.get("session_token") is not None

    profile_resp = client.get("/account/me")
    assert profile_resp.status_code == 200
    assert profile_resp.json()["email"] == "regression-login@example.com"

    logout_resp = client.post("/logout")
    assert logout_resp.status_code == 204

    after_logout_resp = client.get("/account/me")
    assert after_logout_resp.status_code == 401