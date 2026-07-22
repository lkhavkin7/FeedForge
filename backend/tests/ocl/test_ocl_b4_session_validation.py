"""OCL-B4: AuthService::validateSession() — post: true only if valid &
unexpired; rejections always audited; invalidated tokens never revalidate.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.account import UserAccount
from app.models.audit import AuditEntry
from app.models.enums import AccountStatus, Role
from app.models.session_token import SessionToken
from app.models.user import User
from app.services.auth_service import AuthService


def _make_user_with_account(db, email: str) -> User:
    user = User(
        email=email,
        password_hash=User.hash_password("Password1", cost=4),
        role=Role.USER.value,
        account_status=AccountStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()
    db.add(UserAccount(user_id=user.id))
    db.flush()
    return user


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


def test_valid_unexpired_token_validates(db):
    auth_service = AuthService()
    user = _make_user_with_account(db, "oclb4-a@example.com")
    _, raw_token = SessionToken.issue(db, user.id, ttl_hours=24)
    db.commit()

    resolved = auth_service.validate_session(db, raw_token)
    assert resolved is not None
    assert resolved.user_id == user.id


def test_expired_token_rejected_and_audited(db):
    auth_service = AuthService()
    user = _make_user_with_account(db, "oclb4-b@example.com")
    token, raw_token = SessionToken.issue(db, user.id, ttl_hours=24)
    token.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.commit()

    before = _audit_count(db)
    resolved = auth_service.validate_session(db, raw_token)
    after = _audit_count(db)

    assert resolved is None
    assert after - before == 1


def test_invalidated_token_never_revalidates(db):
    auth_service = AuthService()
    user = _make_user_with_account(db, "oclb4-c@example.com")
    token, raw_token = SessionToken.issue(db, user.id, ttl_hours=24)
    db.commit()

    assert auth_service.validate_session(db, raw_token) is not None

    token.invalidate()
    db.commit()

    assert auth_service.validate_session(db, raw_token) is None
    # Retrying again must never flip back to valid.
    assert auth_service.validate_session(db, raw_token) is None
