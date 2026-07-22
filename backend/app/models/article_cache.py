"""ArticleCache (Section 6) — in-memory only, process-wide singleton (the
`article_cache` instance at the bottom of this module). Not Postgres-backed
and not Redis-backed: Section 8's rate-limiter rationale applies here too —
this only needs to be process-local until FeedForge runs on more than one
instance (Future Work).
"""
from __future__ import annotations

import threading
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.enums import Sector, SecurityEventType
from app.security import guards
from app.services.audit_log import AuditLog
from app.services.input_sanitizer import InputSanitizer


class ArticleCache:
    def __init__(self) -> None:
        self._articles: dict[str, list[Article]] = {}
        self._cache_date: date | None = None
        self._last_refreshed: datetime | None = None
        self._lock = threading.Lock()
        self._audit_log = AuditLog()

    def add_articles(self, db: Session, articles: list[Article], *, actor: str = "system") -> None:
        """Satisfies OCL-7 (pre: every article passed validate_article()) —
        the only path that writes the cache. Also maintains OCL-6's
        invariant structurally: a stale cache_date is always cleared before
        any new articles are written, so cacheDate != today implies empty
        holds at every observable point, not just right after purge().
        """
        guards.enforce(
            all(InputSanitizer.validate_article(a) for a in articles),
            "add_articles called with one or more unvalidated articles",
            db=db,
            audit_log=self._audit_log,
            actor=actor,
            event_type=SecurityEventType.ARTICLE_REJECTED,
        )
        with self._lock:
            today = date.today()
            if self._cache_date != today:
                self._articles = {}
                self._cache_date = today
            for article in articles:
                self._articles.setdefault(article.sector.value, []).append(article)
            self._last_refreshed = datetime.now(timezone.utc)

    def purge(self) -> None:
        """Satisfies FR-09, C-03, OCL-6 (Section 7.6). No session/RBAC gate
        — system-triggered, not user-triggered (caller writes the
        CACHE_PURGED audit entry; see jobs/scheduler.py)."""
        with self._lock:
            self._articles = {}
            self._cache_date = None
            self._last_refreshed = None

    def is_stale(self) -> bool:
        return self._cache_date != date.today()

    def get_articles(self, sector: Sector | None = None) -> list[Article]:
        with self._lock:
            if sector is not None:
                return list(self._articles.get(sector.value, []))
            return [a for articles in self._articles.values() for a in articles]

    def get_article_by_id(self, article_id: str) -> Article | None:
        """Phase 5 (FR-07/FR-08): the AI assistant looks up the selected
        article by id before summarizing/answering."""
        with self._lock:
            for articles in self._articles.values():
                for article in articles:
                    if article.article_id == article_id:
                        return article
        return None

    @property
    def cache_date(self) -> date | None:
        return self._cache_date

    @property
    def last_refreshed(self) -> datetime | None:
        return self._last_refreshed


article_cache = ArticleCache()
