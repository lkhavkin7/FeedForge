"""Central OCL-enforcement pattern (Section 10 preamble): one guard used at
every constraint site instead of copy-pasted checks. All violations raise
SecurityConstraintException; violations with a matching SecurityEventType
also write an AuditLog entry.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.models.enums import SecurityEventType

if TYPE_CHECKING:
    from app.services.audit_log import AuditLog


class SecurityConstraintException(Exception):
    """Raised when an OCL precondition fails (Section 10)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def enforce(
    condition: bool,
    message: str,
    *,
    db: Session,
    audit_log: "AuditLog",
    actor: str,
    event_type: SecurityEventType | None = None,
    ip: str | None = None,
) -> None:
    """event_type is optional: some OCL gates (e.g. OCL-4's admin-only read
    on AuditLog itself) have no matching SecurityEventType in the Section
    6.1 enum. Those raise without an audit write rather than inventing a
    mismatched event type — see AuditLog.get_entries().
    """
    if condition:
        return
    if event_type is not None:
        audit_log.log_security_event(db, event_type=event_type, details=message, actor=actor, ip=ip)
        db.commit()
    raise SecurityConstraintException(message)
