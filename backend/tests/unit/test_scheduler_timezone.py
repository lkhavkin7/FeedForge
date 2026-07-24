"""Phase 10.3 DoD: scheduler jobs are pinned to settings.scheduler_timezone,
not whatever timezone the container clock happens to use.
"""
from __future__ import annotations

from app.config import get_settings
from app.jobs.scheduler import create_scheduler


def test_scheduler_jobs_use_configured_timezone():
    settings = get_settings()
    scheduler = create_scheduler()
    jobs = scheduler.get_jobs()
    assert jobs
    for job in jobs:
        assert str(job.trigger.timezone) == settings.scheduler_timezone