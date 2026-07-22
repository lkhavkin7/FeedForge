"""UserAccount model (Section 6). Note: delivery_method appears on both
UserAccount and SubscriptionPreference in the Section 6 class table — that
duplication mirrors the D2 diagram's own field placement, not an error
introduced here (Section 0.2: implement additively, don't editorialize away
what the source model specifies).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func, update
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.db.session import Base
from app.models.enums import DeliveryMethod
from app.models.session_token import SessionToken


class UserAccount(Base):
    __tablename__ = "user_accounts"

    account_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_method: Mapped[DeliveryMethod] = mapped_column(
        String(10), nullable=False, default=DeliveryMethod.EMAIL.value, server_default=DeliveryMethod.EMAIL.value
    )

    user: Mapped["User"] = relationship(back_populates="account")  # noqa: F821

    def logout(self, db: Session) -> None:
        """Satisfies OCL-3: post-condition is that *all* sessions for this
        account end up isValid=false, not just the current one — the same
        bulk-invalidate behavior Section 7.5 reuses for password changes."""
        db.execute(
            update(SessionToken)
            .where(SessionToken.user_id == self.user_id, SessionToken.is_valid.is_(True))
            .values(is_valid=False)
        )

    # update_preference() — Phase 6 (UC-6): sectors, delivery method, email,
    # password changes. Not implemented yet; Phase 1 only needs logout().
