"""Dev convenience: `python -m app.jobs.run_once` triggers the ingestion
pull directly, without waiting for the scheduled 11am job — the direct-call
path the Phase 2 DoD allows for dev testing, ahead of Phase 4's real
manual-refresh HTTP endpoint.
"""
from __future__ import annotations

import asyncio

from app.jobs.scheduler import run_scheduled_ingestion

if __name__ == "__main__":
    asyncio.run(run_scheduled_ingestion())
