"""FastAPI application entrypoint — the single Application/API Tier service
described in Section 5. Phase 0 only stands up the app + a health check;
routers are mounted starting Phase 1.
"""
from __future__ import annotations

from fastapi import FastAPI

from app.config import get_settings

settings = get_settings()

app = FastAPI(title="FeedForge API", version="0.1.0")


@app.get("/health")
def health() -> dict:
    """Liveness/readiness probe — also the Phase 0 DoD smoke check
    (`docker-compose up` boots all 3 services)."""
    return {"status": "ok", "mock_mode": settings.mock_mode}


# Routers are mounted here starting Phase 1:
# from app.routers import auth, dashboard, assistant, account, admin
# app.include_router(auth.router)
# ...
