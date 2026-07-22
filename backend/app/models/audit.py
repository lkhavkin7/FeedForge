"""AuditEntry model (Section 6). Append-only: no code path anywhere in this
codebase may UPDATE or DELETE a row here (Section 8) — enforced by
convention (no such method exists on this class), not by a DB trigger yet.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class AuditEntry(Base):
    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # OCL-10: <=512 chars, sanitized before insert (see AuditLog.log_security_event).
    details: Mapped[str] = mapped_column(String(512), nullable=False)
    # Free text, not a FK: holds either a stable user_id (known users) or
    # the raw attempted email (unknown-account login attempts) — Section 6.
    actor: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
