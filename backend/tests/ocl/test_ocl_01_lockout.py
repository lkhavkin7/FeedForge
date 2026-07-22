"""OCL-1: User — failedLoginAttempts >= 5 => LOCKED + lockoutExpiry set."""
from __future__ import annotations

from datetime import datetime, timezone

from app.config import get_settings
from app.models.enums import AccountStatus, Role
from app.models.user import User

settings = get_settings()


def _make_user(db, email: str) -> User:
    user = User(
        email=email,
        password_hash=User.hash_password("Password1", cost=4),  # low cost for fast tests
        role=Role.USER.value,
        account_status=AccountStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()
    return user


def test_below_threshold_stays_active(db):
    user = _make_user(db, "ocl1-a@example.com")
    for _ in range(settings.lockout_threshold - 1):
        count, status = User.increment_failed_attempts(
            db, user.id, threshold=settings.lockout_threshold, window_minutes=settings.lockout_window_minutes
        )
    assert status == AccountStatus.ACTIVE
    db.refresh(user)
    assert user.lockout_expiry is None


def test_reaching_threshold_locks_with_future_expiry(db):
    user = _make_user(db, "ocl1-b@example.com")
    count = status = None
    for _ in range(settings.lockout_threshold):
        count, status = User.increment_failed_attempts(
            db, user.id, threshold=settings.lockout_threshold, window_minutes=settings.lockout_window_minutes
        )
    assert count == settings.lockout_threshold
    assert status == AccountStatus.LOCKED
    db.refresh(user)
    assert user.account_status == AccountStatus.LOCKED
    assert user.lockout_expiry is not None
    assert user.lockout_expiry > datetime.now(timezone.utc)
