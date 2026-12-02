"""Admin router (Section 7.5, RBAC). Every route here requires ADMIN role
(get_current_admin — Section 8's RBAC control: "ADMIN-only: audit log
reads, account deactivation").
"""
from __future__ import annotations

from datetime import datetime
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User
from app.routers.deps import get_auth_service, get_current_admin
from app.schemas.admin import AuditEntryOut, AuditFilter, AuditLogResponse, UserListResponse, UserSummaryOut
from app.schemas.common import MessageResponse
from app.services.audit_log import AuditLog
from app.services.auth_service import AuthService
from app.security.rate_limit import limiter

router = APIRouter(prefix="/admin", tags=["admin"])
_audit_log = AuditLog()


@router.get("/audit-log", response_model=AuditLogResponse)
def get_audit_log(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    event_type: str | None = Query(default=None, max_length=50),
    actor: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, le=200, ge=1),
    offset: int = Query(default=0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
) -> AuditLogResponse:
    """Satisfies UC-7, OCL-4. The AuditFilter schema (Section 6 decision)
    is assembled here from query params, not accepted as a request body —
    this is a GET."""
    filter_ = AuditFilter(start_date=start_date, end_date=end_date, event_type=event_type, actor=actor)
    entries = _audit_log.get_entries(db, current_user=current_admin, limit=limit, offset=offset, filter=filter_)
    return AuditLogResponse(entries=[AuditEntryOut.model_validate(e) for e in entries])


@router.get("/users", response_model=UserListResponse)
def list_users(
    email: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=50, le=200, ge=1),
    offset: int = Query(default=0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
) -> UserListResponse:
    """Phase 10.1: lets an admin look up a user_id (needed by the
    deactivate/force-unlock routes below) without reading the audit log
    first. A read, gated by the same get_current_admin dependency as
    get_audit_log — no new audit event needed."""
    stmt = select(User)
    if email:
        stmt = stmt.where(User.email.ilike(f"%{email}%"))
    stmt = stmt.order_by(User.id).limit(limit).offset(offset)
    return UserListResponse(users=[UserSummaryOut.model_validate(u) for u in db.execute(stmt).scalars()])


@router.get("/audit-log/export")
@limiter.limit("5/hour")
def export_audit_log(
    request: Request,
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    event_type: str | None = Query(default=None, max_length=50),
    actor: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=1000, le=5000, ge=1),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
) -> Response:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be before end_date.")

    filter_ = AuditFilter(start_date=start_date, end_date=end_date, event_type=event_type, actor=actor)
    entries = _audit_log.get_entries(db, current_user=current_admin, limit=limit, offset=0, filter=filter_)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "type", "details", "actor", "ip", "timestamp"])
    for e in entries:
        writer.writerow([e.id, e.type, e.details, e.actor, e.ip or "", e.timestamp.isoformat()])

    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_log_export.csv"},
    )

def _get_user_or_404(db: Session, user_id: int) -> User:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return target


@router.post("/users/{user_id}/deactivate", response_model=MessageResponse)
@limiter.limit("10/minute")
def deactivate_user(
    request: Request,
    user_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Satisfies UC-8. Irreversible via any user-facing route."""
    target = _get_user_or_404(db, user_id)
    auth_service.deactivate_account(db, target_user=target, actor=str(current_admin.id))
    return MessageResponse(message=f"Account {user_id} deactivated.")


@router.post("/users/{user_id}/force-unlock", response_model=MessageResponse)
@limiter.limit("10/minute")
def force_unlock_user(
    request: Request,
    user_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Bonus admin action (Section 7.5)."""
    target = _get_user_or_404(db, user_id)
    auth_service.force_unlock_account(db, target_user=target, actor=str(current_admin.id))
    return MessageResponse(message=f"Account {user_id} unlocked.")
