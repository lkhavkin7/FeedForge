"""OCL-3: UserAccount::logout() — post: all sessions for that account
isValid=false."""
from __future__ import annotations

from sqlalchemy import select

from app.models.account import UserAccount
from app.models.enums import AccountStatus, Role
from app.models.session_token import SessionToken
from app.models.user import User


def test_logout_invalidates_every_session(db):
    user = User(
        email="ocl3@example.com",
        password_hash=User.hash_password("Password1", cost=4),
        role=Role.USER.value,
        account_status=AccountStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()
    account = UserAccount(user_id=user.id)
    db.add(account)
    db.flush()

    _, raw1 = SessionToken.issue(db, user.id, ttl_hours=24)
    _, raw2 = SessionToken.issue(db, user.id, ttl_hours=24)
    _, raw3 = SessionToken.issue(db, user.id, ttl_hours=24)
    db.flush()

    account.logout(db)
    db.flush()

    sessions = db.execute(select(SessionToken).where(SessionToken.user_id == user.id)).scalars().all()
    assert len(sessions) == 3
    assert all(s.is_valid is False for s in sessions)
