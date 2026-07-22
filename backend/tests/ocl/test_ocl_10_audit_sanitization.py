"""OCL-10: AuditLog::logSecurityEvent() — pre: details sanitized, <=512
chars, no control chars."""
from __future__ import annotations

from app.models.enums import SecurityEventType
from app.services.audit_log import AuditLog


def test_details_truncated_to_512_chars(db):
    audit_log = AuditLog()
    entry = audit_log.log_security_event(
        db, event_type=SecurityEventType.LOGIN_FAILURE, details="x" * 1000, actor="1"
    )
    db.commit()
    assert len(entry.details) <= 512


def test_control_chars_stripped(db):
    audit_log = AuditLog()
    dirty = "hello\x00world\x1bmalicious\x07"
    entry = audit_log.log_security_event(
        db, event_type=SecurityEventType.LOGIN_FAILURE, details=dirty, actor="1"
    )
    db.commit()
    assert "\x00" not in entry.details
    assert "\x1b" not in entry.details
    assert "\x07" not in entry.details
