"""Article (Section 6) — in-memory only, never persisted to Postgres
(C-03/FR-09). Plain dataclass, not a SQLAlchemy model — there is no table.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.models.enums import Sector


@dataclass(frozen=True)
class Article:
    article_id: str
    title: str
    body: str
    source_api: str
    sector: Sector
    published_at: datetime

    # get_summary() — Phase 5, once AIAssistant/GeminiClient exist to back
    # it. Not stubbed here to avoid a half-finished method with nothing
    # real to call.
