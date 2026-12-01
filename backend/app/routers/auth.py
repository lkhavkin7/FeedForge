"""Auth router (Section 5, 7.0, 7.1, 7.4). /register and /login are the only
routes exempt from Security boundary 1's session check.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_db
from app.routers.deps import SESSION_COOKIE_NAME, get_auth_service
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse
from app.security.rate_limit import limiter
from app.services.auth_service import AuthService, WeakPasswordError

router = APIRouter(tags=["auth"])
settings = get_settings()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/register", response_model=RegisterResponse, status_code=201)
@limiter.limit("5/minute;20/hour")
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """Satisfies UC-1, MUC-3 (Section 7.0). Rate-limited per IP (Section 8)
    independently of any per-account check — registration has no lockout
    counter to protect, but unlimited attempts would still make MUC-3
    timing-based enumeration and general abuse cheaper."""
    try:
        auth_service.register(db, email=payload.email, password=payload.password, ip=_client_ip(request))
    except WeakPasswordError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except ValueError as exc:
        # InputSanitizer rejection (e.g. control characters) — independent
        # of whether the email exists, so a distinguishable 400 here isn't
        # an MUC-3 enumeration vector.
        raise HTTPException(status_code=400, detail=str(exc)) from None
    # Always the same response, regardless of whether the email already
    # existed — do not branch this return value (Section 7.0 step 4).
    return RegisterResponse()


@router.post("/login", response_model=LoginResponse)
@limiter.limit("10/minute;50/hour")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> LoginResponse:
    """Satisfies UC-4, MUC-1, MUC-4 (Section 7.1). Rate-limited per IP
    (Section 8), independent of the per-account failed-attempt counter —
    closes TM-01/TM-07: without this, one IP could drive many different
    accounts into lockout regardless of how tight the per-account
    threshold is."""
    try:
        result = await auth_service.login(db, email=payload.email, password=payload.password, ip=_client_ip(request))
    except ValueError:
        # InputSanitizer rejection — same generic 401 as a real auth
        # failure, not a distinguishable 400, so malformed input can't be
        # used to probe the sanitizer independently of MUC-1/MUC-3 defenses.
        raise HTTPException(status_code=401, detail="Invalid email or password.") from None
    if not result.success:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    # Section 6 decision: httpOnly/Secure/SameSite=Strict cookie, not
# localStorage/Authorization header. Secure is gated on
    # behind_tls_proxy, not mock_mode — browsers drop Secure cookies sent
    # back over plain HTTP, which is what this stack runs over locally
    # regardless of whether MOCK_MODE is on.
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=result.raw_token,
        httponly=True,
        secure=settings.behind_tls_proxy,
        samesite="strict",
        max_age=settings.session_ttl_hours * 3600,
    )
    return LoginResponse()


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> Response:
    """Satisfies OCL-3 (Section 7.4)."""
    token_value = request.cookies.get(SESSION_COOKIE_NAME)
    if token_value:
        auth_service.logout(db, token_value)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return Response(status_code=204)
