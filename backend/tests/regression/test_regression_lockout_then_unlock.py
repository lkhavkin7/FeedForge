"""Regression stub: pins the lockout-then-lazy-unlock behavior (OCL-1,
OCL-B2) — 5 failed logins locks the account; once lockout_expiry has
elapsed, the next login attempt lazily unlocks it and succeeds. Extend
this test, don't replace it, if the lockout/unlock flow changes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models.enums import AccountStatus
from app.models.user import User

settings = get_settings()


@pytest.mark.regression
def test_lockout_then_lazy_unlock_regression(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

    email = "regression-lockout@example.com"
    assert client.post("/register", json={"email": email, "password": "Password1"}).status_code == 201

    # Five wrong-password attempts locks the account (this is exactly the
    # scenario a per-IP rate limiter also polices — /login is capped at
    # 10/minute, well above the 5 attempts this test needs).
    for _ in range(settings.lockout_threshold):
        resp = client.post("/login", json={"email": email, "password": "WrongPassword1"})
        assert resp.status_code == 401

    user = db.execute(select(User).where(User.email == email)).scalar_one()
    assert user.account_status == AccountStatus.LOCKED

    # Correct password, but still locked — rejected.
    still_locked_resp = client.post("/login", json={"email": email, "password": "Password1"})
    assert still_locked_resp.status_code == 401

    # Force the lockout window to have already elapsed.
    user.lockout_expiry = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()

    unlocked_resp = client.post("/login", json={"email": email, "password": "Password1"})
    assert unlocked_resp.status_code == 200

    db.refresh(user)
    assert user.account_status == AccountStatus.ACTIVE
    assert user.failed_login_attempts == 0