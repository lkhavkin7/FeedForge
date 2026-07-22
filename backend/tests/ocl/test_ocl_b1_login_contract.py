"""OCL-B1: AuthService::login() — pre: account ACTIVE & <5 fails & password
verifies; post: valid non-expired token, failedLoginAttempts reset, +1
audit entry.
"""
from __future__ import annotations

from sqlalchemy import select

from app.models.audit import AuditEntry
from app.models.user import User
from app.services.auth_service import AuthService

EMAIL = "oclb1@example.com"
PASSWORD = "Password1"


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


async def test_successful_login_contract(db, monkeypatch):
    # Low bcrypt cost + zero artificial delay keep this test fast.
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

    auth_service = AuthService()
    auth_service.register(db, email=EMAIL, password=PASSWORD, ip=None)

    before = _audit_count(db)
    result = await auth_service.login(db, email=EMAIL, password=PASSWORD, ip=None)
    after = _audit_count(db)

    assert result.success is True
    assert result.session is not None
    assert result.session.is_valid is True
    assert result.session.is_expired() is False

    user = User.get_by_email(db, EMAIL)
    assert user.failed_login_attempts == 0
    assert after - before == 1
