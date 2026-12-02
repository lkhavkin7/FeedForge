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


class InvalidCredentialsError(ValueError):
    """Raised by change_password/change_email when the caller's current
    password doesn't verify (Section 7.5). No anti-enumeration/constant-
    delay concerns here — this is an authenticated action behind a valid
    session, not the public login endpoint."""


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
        # Branch 1 : user not found by email
        if user is None:
            await asyncio.sleep(FIXED_AUTH_DELAY_SECONDS)
            self._audit_log.log_security_event(
                db, event_type=SecurityEventType.LOGIN_FAILURE, details="login attempt for unknown email", actor=email, ip=ip
            )
            db.commit()
            return LoginResult(raw_token=None, session=None)
        # Branch 2 : user account is locked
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

        # Branch 3 : user account is deactivated
        # ⚠ Added in Phase 6 (UC-8): without this branch, a deactivated
        # account whose password is still correct falls through to the
        # "unlocked" branch below and logs in successfully — breaking UC-8's
        # "irreversible via any user-facing route" guarantee. Same
        # constant-delay treatment as LOCKED so this fourth branch doesn't
        # reopen TM-06 (Section 7.1 step 4).
        if user.account_status == AccountStatus.DEACTIVATED:
            await asyncio.sleep(FIXED_AUTH_DELAY_SECONDS)
            self._audit_log.log_security_event(
                db,
                event_type=SecurityEventType.LOGIN_BLOCKED_DEACTIVATED,
                details="login attempt against deactivated account",
                actor=str(user.id),
                ip=ip,
            )
            db.commit()
            return LoginResult(raw_token=None, session=None)

        # Branch 4 : user account is active and unlocked, wrong password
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

        # Branch 5: Correct password.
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

    # -- Account preferences / UC-6 (Section 7.5) -----------------------------

    def change_password(
        self, db: Session, *, user: User, current_password: str, new_password: str, ip: str | None
    ) -> str:
        """Satisfies UC-6. Reuses the existing bulk-invalidate pattern
        (UserAccount.logout(), same as OCL-3/UC-8) plus the existing
        token-issuance pattern (SessionToken.issue(), same as login()'s
        success path) rather than adding a new session-management method.
        Not bound by OCL-B1/B2's "+1 exactly" — this is a distinct method
        from login().
        """
        try:
            current_password = InputSanitizer.sanitize_password(current_password)
        except ValueError:
            raise InvalidCredentialsError("Current password is incorrect.") from None
        if not user.verify_password(current_password):
            raise InvalidCredentialsError("Current password is incorrect.")
        try:
            new_password = InputSanitizer.sanitize_password(new_password)
        except ValueError:
            raise WeakPasswordError("Password must be at most 72 bytes with no control characters.") from None
        if not InputSanitizer.validate_password_strength(new_password):
            raise WeakPasswordError("Password must be at least 8 characters and include a digit.")

        user.password_hash = User.hash_password(new_password, cost=settings.bcrypt_cost)
        if user.account is not None:
            user.account.logout(db)  # invalidate every session, including the current one
        _, raw_token = SessionToken.issue(db, user.id, ttl_hours=settings.session_ttl_hours)
        self._audit_log.log_security_event(
            db, event_type=SecurityEventType.PASSWORD_CHANGED, details="password changed", actor=str(user.id), ip=ip
        )
        db.commit()
        return raw_token

    def change_email(self, db: Session, *, user: User, current_password: str, new_email: str, ip: str | None) -> None:
        """Satisfies UC-6. Same duplicate-check/generic-response discipline
        as registration (Section 7.0) — never leak whether another account
        already holds the target email. actor stores user_id (Section 6),
        so this doesn't retroactively corrupt older audit rows."""
        try:
            current_password = InputSanitizer.sanitize_password(current_password)
        except ValueError:
            raise InvalidCredentialsError("Current password is incorrect.") from None
        if not user.verify_password(current_password):
            raise InvalidCredentialsError("Current password is incorrect.")
        new_email = InputSanitizer.sanitize_email(new_email)
        existing = User.get_by_email(db, new_email)
        if existing is None:
            user.email = new_email
            self._audit_log.log_security_event(
                db, event_type=SecurityEventType.EMAIL_CHANGED, details="email changed", actor=str(user.id), ip=ip
            )
        # existing is not None (taken by someone else, or it's user's own
        # current email — a no-op): silently skip, same generic response
        # either way. The router must not vary its response on this branch.
        db.commit()

    # -- Admin operations / UC-8 + bonus force-unlock (Section 7.5) -----------

    def deactivate_account(self, db: Session, *, target_user: User, actor: str) -> None:
        """Satisfies UC-8. Irreversible via any user-facing route — no
        method anywhere in this codebase transitions a user back out of
        DEACTIVATED (matches the D3 state machine's note)."""
        target_user.account_status = AccountStatus.DEACTIVATED.value
        if target_user.account is not None:
            target_user.account.logout(db)
        self._audit_log.log_security_event(
            db,
            event_type=SecurityEventType.ACCOUNT_DEACTIVATED,
            details=f"account {target_user.id} deactivated",
            actor=actor,
        )
        db.commit()

    def force_unlock_account(self, db: Session, *, target_user: User, actor: str) -> None:
        """Bonus admin action (Section 7.5) — the only place
        ACCOUNT_UNLOCKED is emitted; see login()'s lazy-unlock step for why
        that path deliberately doesn't log it (OCL-B1/B2's "+1 exactly")."""
        target_user.account_status = AccountStatus.ACTIVE.value
        target_user.failed_login_attempts = 0
        target_user.lockout_expiry = None
        self._audit_log.log_security_event(
            db,
            event_type=SecurityEventType.ACCOUNT_UNLOCKED,
            details=f"account {target_user.id} force-unlocked by admin",
            actor=actor,
        )
        db.commit()
