"""MUC-3 (account enumeration) is implemented in auth_service.py/
routers/auth.py/routers/account.py but had zero direct test coverage
before Phase 11.2 — this file closes that gap.
"""
from __future__ import annotations


def test_register_response_identical_for_new_and_existing_email(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    r1 = client.post("/register", json={"email": "muc3@example.com", "password": "Password1"})
    r2 = client.post("/register", json={"email": "muc3@example.com", "password": "Password1"})
    assert r1.status_code == r2.status_code == 201
    assert r1.json() == r2.json()


async def test_login_response_identical_shape_unknown_vs_wrong_password(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)
    client.post("/register", json={"email": "muc3-known@example.com", "password": "Password1"})

    r_unknown = client.post("/login", json={"email": "muc3-nobody@example.com", "password": "whatever1"})
    r_wrong = client.post("/login", json={"email": "muc3-known@example.com", "password": "wrongpass1"})
    assert r_unknown.status_code == r_wrong.status_code == 401
    assert r_unknown.json() == r_wrong.json()


def test_change_email_response_identical_whether_target_taken_or_not(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)
    client.post("/register", json={"email": "muc3-taken@example.com", "password": "Password1"})
    client.post("/register", json={"email": "muc3-self@example.com", "password": "Password1"})
    client.post("/login", json={"email": "muc3-self@example.com", "password": "Password1"})

    r_taken = client.post("/account/change-email", json={"current_password": "Password1", "new_email": "muc3-taken@example.com"})
    r_free = client.post("/account/change-email", json={"current_password": "Password1", "new_email": "muc3-brand-new@example.com"})
    assert r_taken.status_code == r_free.status_code == 200
    assert r_taken.json() == r_free.json()