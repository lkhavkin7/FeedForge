"""FastAPI application entrypoint — the single Application/API Tier service
described in Section 5.
"""
from __future__ import annotations

from fastapi import FastAPI

from app.config import get_settings
from app.routers import auth

settings = get_settings()

app = FastAPI(title="FeedForge API", version="0.1.0")

app.include_router(auth.router)


@app.get("/health")
def health() -> dict:
    """Liveness/readiness probe — also the Phase 0 DoD smoke check
    (`docker-compose up` boots all 3 services)."""
    return {"status": "ok", "mock_mode": settings.mock_mode}


# Remaining routers mounted as their phases land:
# from app.routers import dashboard, assistant, account, admin
# app.include_router(dashboard.router)
# ...
