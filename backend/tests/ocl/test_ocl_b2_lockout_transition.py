"""OCL-B2: AuthService::login() (5th failure) — post: LOCKED, future
lockoutExpiry, failedLoginAttempts=5, no token issued, +1 audit entry.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.config import get_settings
from app.models.audit import AuditEntry
from app.models.enums import AccountStatus
from app.models.user import User
from app.services.auth_service import AuthService

EMAIL = "oclb2@example.com"
PASSWORD = "Password1"
settings = get_settings()


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


async def test_fifth_failure_locks_account(db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

    auth_service = AuthService()
    auth_service.register(db, email=EMAIL, password=PASSWORD, ip=None)

    for _ in range(settings.lockout_threshold - 1):
        result = await auth_service.login(db, email=EMAIL, password="WrongPassword1", ip=None)
        assert result.success is False

    before = _audit_count(db)
    result = await auth_service.login(db, email=EMAIL, password="WrongPassword1", ip=None)
    after = _audit_count(db)

    assert result.success is False
    assert result.session is None

    user = User.get_by_email(db, EMAIL)
    assert user.failed_login_attempts == settings.lockout_threshold
    assert user.account_status == AccountStatus.LOCKED
    assert user.lockout_expiry is not None
    assert user.lockout_expiry > datetime.now(timezone.utc)
    assert after - before == 1
