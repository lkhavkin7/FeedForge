"""AuditLog service (Section 6/10). Append-only writer + reader for
AuditEntry. get_entries() ships in two stages per the Section 6 decision:
Phase 1 builds the minimal (limit, offset) signature so OCL-4's RBAC gate is
testable immediately; Phase 6 extends it additively with a full AuditFilter
parameter — same method, not a second one.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditEntry
from app.models.enums import Role, SecurityEventType
from app.models.user import User
from app.services.input_sanitizer import InputSanitizer


class AuditLog:
    def log_security_event(
        self,
        db: Session,
        *,
        event_type: SecurityEventType,
        details: str,
        actor: str,
        ip: str | None = None,
    ) -> AuditEntry:
        """Satisfies OCL-10 (sanitized, <=512 chars, no control chars).
        Adds + flushes but does not commit — callers own the transaction
        boundary so the audit write commits atomically with whatever
        business-state change it documents (Section 7.1 step 5).
        """
        entry = AuditEntry(
            type=event_type.value,
            details=InputSanitizer.sanitize_for_audit(details),
            actor=actor,
            ip=ip,
        )
        db.add(entry)
        db.flush()
        return entry

    def get_entries(
        self, db: Session, *, current_user: User, limit: int = 50, offset: int = 0
    ) -> list[AuditEntry]:
        """Satisfies OCL-4: pre: caller.role == ADMIN. Phase-1 minimal
        signature — see module docstring."""
        from app.security import guards  # local import: avoids a guards<->audit_log import cycle

        guards.enforce(
            current_user.role == Role.ADMIN.value,
            "ADMIN role required to read audit log",
            db=db,
            audit_log=self,
            actor=str(current_user.id),
        )
        stmt = (
            select(AuditEntry)
            .order_by(AuditEntry.timestamp.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(db.execute(stmt).scalars())
