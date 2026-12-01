"""Dashboard router (Section 5, 7.3, FR-05, FR-06, UC-3 search half, UC-5).
Every route here requires a valid session (Security boundary 1).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.jobs.scheduler import ingestion_pipeline
from app.models.article_cache import article_cache
from app.models.enums import Sector, SecurityEventType
from app.routers.deps import SESSION_COOKIE_NAME, get_auth_service, get_current_user
from app.schemas.dashboard import ArticleListResponse, ArticleOut, RefreshResponse
from app.services.audit_log import AuditLog
from app.services.auth_service import AuthService
from app.services.input_sanitizer import InputSanitizer
from app.security.rate_limit import limiter

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
_audit_log = AuditLog()


@router.get("/articles", response_model=ArticleListResponse)
def list_articles(
    sector: Sector | None = None,
    q: str | None = Query(default=None, max_length=200),
    current_user=Depends(get_current_user),
) -> ArticleListResponse:
    """Satisfies FR-05, UC-3 (search half): today's cache, filterable by
    sector and/or keyword."""
    articles = article_cache.get_articles(sector)
    if q:
        needle = InputSanitizer.sanitize_search_query(q).lower()
        if needle:
            articles = [a for a in articles if needle in a.title.lower() or needle in a.body.lower()]
    return ArticleListResponse(
        articles=[
            ArticleOut(
                article_id=a.article_id,
                title=a.title,
                body=a.body,
                source_api=a.source_api,
                sector=a.sector.value,
                published_at=a.published_at,
            )
            for a in articles
        ],
        cache_date=article_cache.cache_date,
        last_refreshed=article_cache.last_refreshed,
    )


@router.post("/refresh", response_model=RefreshResponse, status_code=202)
@limiter.limit("3/minute")
async def manual_refresh(
    request: Request,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> RefreshResponse:
    """Satisfies FR-06, UC-5, OCL-9. Section 7.3's implementation note: the
    "+1 audit entry regardless of outcome" guarantee is enforced here, in
    the router, not solely inside IngestionPipeline.manual_refresh() —
    a rejected (invalid-session) request never reaches that method at all.
    The router resolves the raw cookie into a SessionToken itself and
    passes that resolved object down, never the raw cookie string.
    """
    token_value = request.cookies.get(SESSION_COOKIE_NAME)
    client_ip = request.client.host if request.client else None

    # audit_rejection=False: this router owns the single audit write for
    # this endpoint (REFRESH_DENIED/REFRESH_TRIGGERED below). Letting
    # validate_session() also self-audit a SESSION_EXPIRED entry on a
    # found-but-invalid token would double the count on that branch.
    session = auth_service.validate_session(db, token_value, ip=client_ip, audit_rejection=False)

    if session is None:
        _audit_log.log_security_event(
            db,
            event_type=SecurityEventType.REFRESH_DENIED,
            details="manual refresh denied: invalid or missing session",
            actor="unknown",  # no user_id/email available for an unauthenticated request
            ip=client_ip,
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Not authenticated.")

    _audit_log.log_security_event(
        db,
        event_type=SecurityEventType.REFRESH_TRIGGERED,
        details="manual refresh triggered",
        actor=str(session.user_id),
        ip=client_ip,
    )
    db.commit()

    count = await ingestion_pipeline.manual_refresh(db, session)
    return RefreshResponse(message="Refresh complete.", articles_cached=count)
