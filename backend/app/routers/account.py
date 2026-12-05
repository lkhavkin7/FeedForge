"""Account router (Section 7.5, FR-10, UC-6). Every route here requires a
valid session and operates only on the caller's own account (Security
boundary 1; no elevated role needed — ordinary owner-only writes).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db
from app.models.enums import DeliveryMethod, Sector
from app.models.user import User
from app.routers.deps import SESSION_COOKIE_NAME, get_auth_service, get_current_user
from app.schemas.account import (
    AccountProfileResponse,
    ChangeEmailRequest,
    ChangePasswordRequest,
    PreferencesResponse,
    UpdatePreferencesRequest,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService, InvalidCredentialsError, WeakPasswordError
from app.security.rate_limit import limiter

router = APIRouter(prefix="/account", tags=["account"])
settings = get_settings()


@router.get("/me", response_model=AccountProfileResponse)
def get_profile(current_user: User = Depends(get_current_user)) -> AccountProfileResponse:
    """Also doubles as the frontend's "am I logged in, and am I an admin"
    check (Section 5 boundary 1 already gates this route)."""
    sectors = current_user.subscription.get_sectors() if current_user.subscription else []
    delivery_method = current_user.account.delivery_method if current_user.account else DeliveryMethod.EMAIL.value
    return AccountProfileResponse(
        email=current_user.email,
        role=current_user.role,
        sectors=[s.value for s in sectors],
        delivery_method=delivery_method,
    )


@router.patch("/preferences", response_model=PreferencesResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PreferencesResponse:
    """Satisfies UC-6: update_sectors() / update_preference()."""
    if payload.sectors is not None:
        try:
            sectors = [Sector(s) for s in payload.sectors]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid sector: {exc}") from None
        current_user.subscription.update_sectors(sectors)

    if payload.delivery_method is not None:
        try:
            delivery_method = DeliveryMethod(payload.delivery_method)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid delivery method: {exc}") from None
        current_user.account.update_preference(delivery_method=delivery_method)
        # Keep the duplicated field (Section 6's note) in sync.
        current_user.subscription.delivery_method = delivery_method.value

    db.commit()
    return PreferencesResponse(
        sectors=[s.value for s in current_user.subscription.get_sectors()],
        delivery_method=current_user.account.delivery_method,
    )


@router.post("/change-password", response_model=MessageResponse)
@limiter.limit("5/hour")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Satisfies UC-6. Invalidates every existing session and issues a
    fresh one — same bulk-invalidate + reissue pattern as logout()/login().
    """
    # Phase 10.2: record client IP like every other audit event does,
    # instead of hardcoding None.
    client_ip = request.client.host if request.client else None
    try:
        raw_token = auth_service.change_password(
            db,
            user=current_user,
            current_password=payload.current_password,
            new_password=payload.new_password,
            ip=client_ip,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except WeakPasswordError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.behind_tls_proxy,
        samesite="strict",
        max_age=settings.session_ttl_hours * 3600,
    )
    return MessageResponse(message="Password changed.")


@router.post("/change-email", response_model=MessageResponse)
@limiter.limit("5/hour")
def change_email(
    payload: ChangeEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Satisfies UC-6. Same anti-enumeration discipline as registration —
    the response never reveals whether another account already holds the
    target email."""
    # Phase 10.2: record client IP like every other audit event does,
    # instead of hardcoding None.
    client_ip = request.client.host if request.client else None
    try:
        auth_service.change_email(
            db,
            user=current_user,
            current_password=payload.current_password,
            new_email=payload.new_email,
            ip=client_ip,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return MessageResponse(message="If that email can be used, your account has been updated.")
