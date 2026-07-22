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
