"""FastAPI application entrypoint — the single Application/API Tier service
described in Section 5.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.jobs.scheduler import create_scheduler
from app.routers import account, admin, assistant, auth, dashboard

settings = get_settings()
scheduler = create_scheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(title="FeedForge API", version="0.1.0", lifespan=lifespan)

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

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(assistant.router)
app.include_router(account.router)
app.include_router(admin.router)


@app.get("/health")
def health() -> dict:
    """Liveness/readiness probe — also the Phase 0 DoD smoke check
    (`docker-compose up` boots all 3 services)."""
    return {"status": "ok", "mock_mode": settings.mock_mode}


# Phase 7 hardening (rate limiting, CSP/HSTS headers) attaches here.
