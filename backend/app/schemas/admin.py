"""AuditFilter (Section 6 decision, D2's getEntries(filter: AuditFilter)
signature) — all fields optional, defined once here and reused by both the
Phase 1 service-layer call (filter=None) and this Phase 6 admin route.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditFilter(BaseModel):
    start_date: datetime | None = None
    end_date: datetime | None = None
    event_type: str | None = None
    actor: str | None = None


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    details: str
    actor: str
    ip: str | None
    timestamp: datetime


class AuditLogResponse(BaseModel):
    entries: list[AuditEntryOut]


class UserSummaryOut(BaseModel):
    """Phase 10.1: lets an admin find a user_id without reading the audit
    log first (UC-8 and force-unlock both require one as a path param)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: str
    account_status: str
    failed_login_attempts: int
    created_at: datetime


class UserListResponse(BaseModel):
    users: list[UserSummaryOut]
