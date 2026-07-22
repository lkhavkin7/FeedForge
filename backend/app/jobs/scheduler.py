"""APScheduler jobs (Section 7.3, 7.6). Two independent jobs: 11am ingestion
(+ dispatch, once Phase 3 wires the hook) and midnight purge — not chained,
not related, per Section 7.6 step 1.
"""
from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.db.session import SessionLocal
from app.models.article_cache import article_cache
from app.models.enums import SecurityEventType
from app.services.audit_log import AuditLog
from app.services.ingestion_pipeline import IngestionPipeline

ingestion_pipeline = IngestionPipeline()
_audit_log = AuditLog()


async def run_scheduled_ingestion() -> None:
    """Section 7.3 steps 1-7. A background job has no request-scoped
    session, so it opens and closes its own."""
    db = SessionLocal()
    try:
        await ingestion_pipeline.run_daily_pull(db, actor="scheduler")
    finally:
        db.close()


async def run_midnight_purge() -> None:
    """Section 7.6: FR-09/C-03 GDPR data-minimization purge. No
    session/RBAC gate — system-triggered, independent of the 11am job."""
    db = SessionLocal()
    try:
        article_cache.purge()
        _audit_log.log_security_event(
            db, event_type=SecurityEventType.CACHE_PURGED, details="scheduled midnight purge", actor="scheduler"
        )
        db.commit()
    finally:
        db.close()


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(run_scheduled_ingestion, CronTrigger(hour=11, minute=0), id="daily_ingestion", replace_existing=True)
    scheduler.add_job(run_midnight_purge, CronTrigger(hour=0, minute=0), id="midnight_purge", replace_existing=True)
    return scheduler
