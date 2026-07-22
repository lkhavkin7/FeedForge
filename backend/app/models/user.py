"""User model (Section 6). Satisfies OCL-1 (lockout invariant) and OCL-2
(password hash format) by construction: hash_password always produces a
$2b$-prefixed 60-char bcrypt hash, and increment_failed_attempts is the only
path that can set failed_login_attempts >= threshold, and it always sets
LOCKED + lockout_expiry in the same atomic statement.
"""
from __future__ import annotations

from datetime import datetime

import bcrypt
from sqlalchemy import DateTime, Integer, String, case, func, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.db.session import Base
from app.models.enums import AccountStatus, Role


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # OCL-2: bcrypt hashes are always exactly 60 chars, "$2b$..." prefixed.
    password_hash: Mapped[str] = mapped_column(String(60), nullable=False)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    account_status: Mapped[AccountStatus] = mapped_column(
        String(20), nullable=False, default=AccountStatus.ACTIVE.value, server_default=AccountStatus.ACTIVE.value
    )
    lockout_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    role: Mapped[Role] = mapped_column(String(10), nullable=False, default=Role.USER.value, server_default=Role.USER.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    account: Mapped["UserAccount"] = relationship(back_populates="user", uselist=False)  # noqa: F821
    subscription: Mapped["SubscriptionPreference"] = relationship(back_populates="user", uselist=False)  # noqa: F821
    sessions: Mapped[list["SessionToken"]] = relationship(back_populates="user")  # noqa: F821

    # -- Section 7.0/7.1 methods -------------------------------------------------

    @staticmethod
    def hash_password(password: str, *, cost: int) -> str:
        """Satisfies OCL-2. bcrypt cost from settings.bcrypt_cost (>=12, NFR-03)."""
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=cost)).decode("ascii")

    def verify_password(self, password: str) -> bool:
        return bcrypt.checkpw(password.encode("utf-8"), self.password_hash.encode("ascii"))

    @classmethod
    def increment_failed_attempts(
        cls, db: Session, user_id: int, *, threshold: int, window_minutes: int
    ) -> tuple[int, AccountStatus]:
        """Single atomic UPDATE ... RETURNING (Section 7.1) — increment,
        conditional lockout-set, and read-back all in one round-trip. Never
        read-then-write, which is what closes TM-04's counter race.
        Satisfies OCL-1, OCL-B2.
        """
        new_count = cls.failed_login_attempts + 1
        stmt = (
            update(cls)
            .where(cls.id == user_id)
            .values(
                failed_login_attempts=new_count,
                account_status=case(
                    (new_count >= threshold, AccountStatus.LOCKED.value),
                    else_=cls.account_status,
                ),
                lockout_expiry=case(
                    (new_count >= threshold, func.now() + func.make_interval(0, 0, 0, 0, 0, window_minutes)),
                    else_=cls.lockout_expiry,
                ),
            )
            .returning(cls.failed_login_attempts, cls.account_status)
        )
        row = db.execute(stmt).one()
        return row.failed_login_attempts, AccountStatus(row.account_status)

    @classmethod
    def get_by_email(cls, db: Session, email: str) -> "User | None":
        return db.execute(select(cls).where(cls.email == email)).scalar_one_or_none()
