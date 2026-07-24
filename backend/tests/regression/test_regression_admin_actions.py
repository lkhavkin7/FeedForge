"""Regression stub: pins admin deactivate (UC-8) and force-unlock (bonus
admin action) behavior. Extend this test, don't replace it, if either
admin action changes.
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.enums import AccountStatus, Role
from app.models.user import User


def _patch_fast_auth(monkeypatch) -> None:
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)


@pytest.mark.regression
def test_admin_deactivate_locks_target_out_regression(client, db, monkeypatch):
    _patch_fast_auth(monkeypatch)

    client.post("/register", json={"email": "regression-admin-a@example.com", "password": "Password1"})
    client.post("/login", json={"email": "regression-admin-a@example.com", "password": "Password1"})
    admin = db.execute(select(User).where(User.email == "regression-admin-a@example.com")).scalar_one()
    admin.role = Role.ADMIN.value
    db.commit()

    target_email = "regression-target-deactivate@example.com"
    client.post("/register", json={"email": target_email, "password": "Password1"})
    target = db.execute(select(User).where(User.email == target_email)).scalar_one()

    resp = client.post(f"/admin/users/{target.id}/deactivate")
    assert resp.status_code == 200

    db.refresh(target)
    assert target.account_status == AccountStatus.DEACTIVATED

    client.cookies.delete("session_token")
    login_resp = client.post("/login", json={"email": target_email, "password": "Password1"})
    assert login_resp.status_code == 401


@pytest.mark.regression
def test_admin_force_unlock_resets_lockout_regression(client, db, monkeypatch):
    _patch_fast_auth(monkeypatch)

    client.post("/register", json={"email": "regression-admin-b@example.com", "password": "Password1"})
    client.post("/login", json={"email": "regression-admin-b@example.com", "password": "Password1"})
    admin = db.execute(select(User).where(User.email == "regression-admin-b@example.com")).scalar_one()
    admin.role = Role.ADMIN.value
    db.commit()

    target_email = "regression-target-unlock@example.com"
    client.post("/register", json={"email": target_email, "password": "Password1"})
    target = db.execute(select(User).where(User.email == target_email)).scalar_one()
    target.account_status = AccountStatus.LOCKED.value
    target.failed_login_attempts = 5
    db.commit()

    resp = client.post(f"/admin/users/{target.id}/force-unlock")
    assert resp.status_code == 200

    db.refresh(target)
    assert target.account_status == AccountStatus.ACTIVE
    assert target.failed_login_attempts == 0