"""SessionToken model (Section 6). Opaque, cryptographically-random,
server-side-validated — not a JWT (Section 6 decision). token_value stores
the SHA-256 hash of the raw token, never the raw value (Section 6 decision:
fast deterministic hash, never bcrypt, since validation happens on every
protected request).
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.db.session import Base


class SessionToken(Base):
    __tablename__ = "session_tokens"

    token_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    # Field name (token_value) matches D2's diagram even though it holds a
    # hash, not the raw token — Section 0.2's "purely additive, don't
    # silently rename" convention.
    token_value: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    user: Mapped["User"] = relationship(back_populates="sessions")  # noqa: F821

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def issue(cls, db: Session, user_id: int, *, ttl_hours: int) -> tuple["SessionToken", str]:
        """Satisfies OCL-B1 (issues a valid non-expired token on successful
        login)."""
        raw_token = secrets.token_urlsafe(32)
        token = cls(
            user_id=user_id,
            token_value=cls.hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
        )
        db.add(token)
        db.flush()
        return token, raw_token

    def invalidate(self) -> None:
        """Satisfies OCL-3, OCL-B4 ('invalidated tokens never revalidate')."""
        self.is_valid = False

    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) >= self.expires_at
