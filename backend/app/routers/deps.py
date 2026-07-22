"""Shared FastAPI dependencies. get_current_user is Security boundary 1
(Section 5): required on every route except /register and /login.
"""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.enums import Role
from app.models.user import User
from app.services.auth_service import AuthService

SESSION_COOKIE_NAME = "session_token"

_auth_service = AuthService()


def get_auth_service() -> AuthService:
    return _auth_service


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    token_value = request.cookies.get(SESSION_COOKIE_NAME)
    client_ip = request.client.host if request.client else None
    session = auth_service.validate_session(db, token_value, ip=client_ip)
    if session is None:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return session.user


def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    """RBAC gate for the whole /admin/* namespace (Section 8). Defense in
    depth alongside AuditLog.get_entries()'s own OCL-4 guard — this is
    what makes "admin-only routes reject non-admins with 403" true at the
    HTTP layer for every admin route, not just the audit-log read."""
    if current_user.role != Role.ADMIN.value:
        raise HTTPException(status_code=403, detail="Admin role required.")
    return current_user
