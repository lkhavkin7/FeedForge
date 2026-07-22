"""AuthService (Section 6/7.0/7.1). Satisfies UC-1, UC-4, NFR-03, MUC-1,
MUC-3, MUC-4, OCL-B1/B2/B4, and closes TM-04/05/06.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.models.account import UserAccount
from app.models.enums import AccountStatus, Role, SecurityEventType
from app.models.session_token import SessionToken
from app.models.subscription import SubscriptionPreference
from app.models.user import User
from app.services.audit_log import AuditLog
from app.services.input_sanitizer import InputSanitizer

settings = get_settings()

# Tuned to exceed real bcrypt-verify time at settings.bcrypt_cost so all
# three login outcomes (unknown email / locked / unlocked) take the same
# wall-clock time — Section 7.1 step 4, closes TM-06.
FIXED_AUTH_DELAY_SECONDS = 0.35


class WeakPasswordError(ValueError):
    """Raised when a password fails the Section 7.0 strength rule. Distinct
    from the anti-enumeration path — password strength doesn't depend on
    whether the email already exists, so a distinguishable 400 here is not
    an enumeration vector."""


@dataclass
class LoginResult:
    raw_token: str | None
    session: SessionToken | None

    @property
    def success(self) -> bool:
        return self.raw_token is not None


class AuthService:
    def __init__(self) -> None:
        self._audit_log = AuditLog()

    # -- UC-1 / MUC-3 -------------------------------------------------------

    def register(self, db: Session, *, email: str, password: str, ip: str | None) -> None:
        """Section 7.0. Always returns the same generic outcome regardless
        of whether the email already existed — callers (the router) must
        not vary the HTTP response based on this method's internal branch.
        """
        email = InputSanitizer.sanitize_email(email)
        password = InputSanitizer.sanitize_password(password)
        if not InputSanitizer.validate_password_strength(password):
            raise WeakPasswordError("Password must be at least 8 characters and include a digit.")

        # Hash unconditionally — this is the dominant cost (bcrypt cost>=12)
        # and running it on both branches keeps duplicate-email vs.
        # new-email timing comparable (Section 7.0 step 4, MUC-3).
        password_hash = User.hash_password(password, cost=settings.bcrypt_cost)

        existing = User.get_by_email(db, email)
        if existing is None:
            user = User(email=email, password_hash=password_hash, role=Role.USER.value, account_status=AccountStatus.ACTIVE.value)
            db.add(user)
            db.flush()
            db.add(UserAccount(user_id=user.id))
            db.add(SubscriptionPreference(user_id=user.id, sectors=[]))
            self._audit_log.log_security_event(
                db,
                event_type=SecurityEventType.ACCOUNT_CREATED,
                details="account registered",
                actor=str(user.id),
                ip=ip,
            )
        db.commit()

    # -- UC-4 -----------------------------------------------------------------

    async def login(self, db: Session, *, email: str, password: str, ip: str | None) -> LoginResult:
        """Section 7.1. Exactly one AuditLog entry per call, on every
        branch. Satisfies OCL-B1, OCL-B2."""
        email = InputSanitizer.sanitize_email(email)
        password = InputSanitizer.sanitize_password(password)

        user = User.get_by_email(db, email)

        # Step 3: lazy unlock, checked before branching. Never audited here
        # (see AuthService docstring / Section 7.1 step 3) — OCL-B1/B2 both
        # require login() to write exactly +1 audit entry, and this
        # transition isn't one of the three branches below.
        if (
            user is not None
            and user.account_status == AccountStatus.LOCKED
            and user.lockout_expiry is not None
            and user.lockout_expiry <= datetime.now(timezone.utc)
        ):
            user.account_status = AccountStatus.ACTIVE.value
            user.failed_login_attempts = 0
            user.lockout_expiry = None
            db.flush()

        if user is None:
            await asyncio.sleep(FIXED_AUTH_DELAY_SECONDS)
            self._audit_log.log_security_event(
                db, event_type=SecurityEventType.LOGIN_FAILURE, details="login attempt for unknown email", actor=email, ip=ip
            )
            db.commit()
            return LoginResult(raw_token=None, session=None)

        if user.account_status == AccountStatus.LOCKED:
            await asyncio.sleep(FIXED_AUTH_DELAY_SECONDS)
            self._audit_log.log_security_event(
                db,
                event_type=SecurityEventType.LOGIN_BLOCKED_LOCKED,
                details="login attempt against locked account",
                actor=str(user.id),
                ip=ip,
            )
            db.commit()
            return LoginResult(raw_token=None, session=None)

        # Unlocked: run the real bcrypt verify concurrently with the fixed
        # delay, so total wall time is max(bcrypt_time, delay) — no dummy
        # hash, no separate sleep tacked on afterward.
        delay_task = asyncio.create_task(asyncio.sleep(FIXED_AUTH_DELAY_SECONDS))
        password_ok = await run_in_threadpool(user.verify_password, password)
        await delay_task

        if not password_ok:
            new_count, new_status = User.increment_failed_attempts(
                db, user.id, threshold=settings.lockout_threshold, window_minutes=settings.lockout_window_minutes
            )
            event_type = SecurityEventType.ACCOUNT_LOCKED if new_status == AccountStatus.LOCKED else SecurityEventType.LOGIN_FAILURE
            self._audit_log.log_security_event(
                db, event_type=event_type, details=f"failed login attempt (count={new_count})", actor=str(user.id), ip=ip
            )
            db.commit()
            return LoginResult(raw_token=None, session=None)

        # Correct password.
        user.failed_login_attempts = 0
        session, raw_token = SessionToken.issue(db, user.id, ttl_hours=settings.session_ttl_hours)
        if user.account is not None:
            user.account.last_login = datetime.now(timezone.utc)
        self._audit_log.log_security_event(
            db, event_type=SecurityEventType.LOGIN_SUCCESS, details="login succeeded", actor=str(user.id), ip=ip
        )
        db.commit()
        return LoginResult(raw_token=raw_token, session=session)

    # -- Logout / OCL-3 -------------------------------------------------------

    def logout(self, db: Session, token_value: str) -> None:
        """Section 7.4. Delegates the bulk-invalidate to
        UserAccount.logout() (OCL-3's actual subject)."""
        token_hash = SessionToken.hash_token(token_value)
        session = db.execute(select(SessionToken).where(SessionToken.token_value == token_hash)).scalar_one_or_none()
        if session is None:
            return
        user = db.get(User, session.user_id)
        if user is not None and user.account is not None:
            user.account.logout(db)
            self._audit_log.log_security_event(
                db, event_type=SecurityEventType.LOGOUT, details="user logged out", actor=str(user.id), ip=None
            )
        db.commit()

    # -- Session validation / OCL-B4 / MUC-4 -----------------------------------

    def validate_session(
        self, db: Session, token_value: str | None, *, ip: str | None = None, audit_rejection: bool = True
    ) -> SessionToken | None:
        """Section 5 boundary 1. Returns the resolved SessionToken (with
        .user loaded) or None. Rejections are audited when a real session
        row was found but is invalid/expired; a token that matches nothing
        at all is not audited (no user to attribute it to, and with a
        256-bit random token space, "matches nothing" is overwhelmingly "no
        cookie sent" rather than a forgery attempt) — see Section 6's actor
        free-text note.

        audit_rejection=False lets a caller that owns its own "+1 audit
        entry regardless of outcome" contract (OCL-9's manual-refresh
        router — Section 7.3's implementation note) take full
        responsibility for the audit write itself, without this method
        also writing SESSION_EXPIRED and double-counting.
        """
        if not token_value:
            return None
        token_hash = SessionToken.hash_token(token_value)
        session = db.execute(select(SessionToken).where(SessionToken.token_value == token_hash)).scalar_one_or_none()
        if session is None:
            return None
        if not session.is_valid or session.is_expired():
            if audit_rejection:
                self._audit_log.log_security_event(
                    db,
                    event_type=SecurityEventType.SESSION_EXPIRED,
                    details="rejected invalid or expired session token",
                    actor=str(session.user_id),
                    ip=ip,
                )
                db.commit()
            return None
        return session
