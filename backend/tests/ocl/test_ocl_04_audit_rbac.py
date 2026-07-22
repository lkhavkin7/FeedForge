"""OCL-4: AuditLog::getEntries() — pre: caller.role == ADMIN.

Tested at the service layer per the Section 6 decision (the HTTP route and
full AuditFilter both wait for Phase 6 — see footnote 1, Section 10).
"""
from __future__ import annotations

import pytest

from app.models.enums import AccountStatus, Role, SecurityEventType
from app.models.user import User
from app.security.guards import SecurityConstraintException
from app.services.audit_log import AuditLog


def _make_user(db, email: str, role: str) -> User:
    user = User(
        email=email,
        password_hash=User.hash_password("Password1", cost=4),
        role=role,
        account_status=AccountStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()
    return user


def test_non_admin_denied(db):
    audit_log = AuditLog()
    regular_user = _make_user(db, "ocl4-user@example.com", Role.USER.value)
    with pytest.raises(SecurityConstraintException):
        audit_log.get_entries(db, current_user=regular_user)


def test_admin_allowed(db):
    audit_log = AuditLog()
    admin = _make_user(db, "ocl4-admin@example.com", Role.ADMIN.value)
    audit_log.log_security_event(
        db, event_type=SecurityEventType.LOGIN_SUCCESS, details="test entry", actor=str(admin.id)
    )
    db.commit()
    entries = audit_log.get_entries(db, current_user=admin)
    assert isinstance(entries, list)
    assert len(entries) >= 1
