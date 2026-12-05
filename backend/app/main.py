"""FastAPI application entrypoint — the single Application/API Tier service
described in Section 5.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware

from app.config import get_settings
from app.jobs.scheduler import create_scheduler
from app.logging_config import configure_logging
from app.routers import account, admin, assistant, auth, dashboard
from app.security.headers import SecurityHeadersMiddleware
from app.security.rate_limit import enforce_default_limit, limiter

configure_logging()

settings = get_settings()
scheduler = create_scheduler()

# This starts the timer for the Scheduler
@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="FeedForge API",
    version="0.1.0",
    lifespan=lifespan,
    dependencies=[Depends(enforce_default_limit)],
)

# Section 8: rate limiter (TM-01/TM-07 closure — see routers/auth.py for
# the actual per-route limits on /register, /login).
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Section 8: CSP + a few cheap defense-in-depth response headers.
app.add_middleware(SecurityHeadersMiddleware)

# Section 8: TLS enforcement "in the app" — gated on behind_tls_proxy,
# not mock_mode. mock_mode=False just means real API keys are in use; it
# says nothing about whether a TLS terminator actually sits in front of
# this process. Redirecting to HTTPS when there's no HTTPS to redirect to
# (true for every local docker-compose run, mock or live) breaks the app.
if settings.behind_tls_proxy:
    app.add_middleware(HTTPSRedirectMiddleware)

# Phase 4: the React dev server is a different origin (Section 5's client
# boundary uses a cookie, which requires allow_credentials + an explicit
# origin — "*" is rejected by browsers once credentials are involved).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth.router)
api_v1.include_router(dashboard.router)
api_v1.include_router(assistant.router)
api_v1.include_router(account.router)
api_v1.include_router(admin.router)
app.include_router(api_v1)


@app.get("/health")
@limiter.exempt
def health() -> dict:
    """Liveness/readiness probe — also the Phase 0 DoD smoke check
    (`docker-compose up` boots all 3 services)."""
    return {"status": "ok", "mock_mode": settings.mock_mode}
