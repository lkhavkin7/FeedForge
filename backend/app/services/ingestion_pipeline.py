"""IngestionPipeline (Section 6/7.3). Satisfies FR-03, NFR-02, OCL-6/7 (via
ArticleCache), and closes the "one dead source shouldn't kill the whole
pull" requirement.
"""
from __future__ import annotations

import asyncio
import uuid
from typing import Awaitable, Callable

from sqlalchemy.orm import Session

from app.adapters.news import (
    GNewsAdapter,
    GuardianAdapter,
    MediastackAdapter,
    NewsAPIAdapter,
    NYTimesAdapter,
)
from app.adapters.news.base import NewsAPIClient, RawArticle, describe_fetch_error
from app.models.article import Article
from app.models.article_cache import article_cache
from app.models.enums import Sector, SecurityEventType
from app.models.session_token import SessionToken
from app.security.guards import SecurityConstraintException
from app.services.audit_log import AuditLog
from app.services.input_sanitizer import InputSanitizer

# Phase 3 (Section 7.3 step 7, phase-sequencing note): EmailDigestService
# swaps this in for the real dispatch_digests() call. Same job, additive —
# not a refactor. Signature: (db, *, actor) -> Awaitable[int] (subscriber
# count) once wired; the Phase 2 no-op returns None.
DispatchHook = Callable[..., Awaitable[object]]


async def _noop_dispatch_hook(db: Session, *, actor: str) -> None:
    return None


def normalize(raw: RawArticle) -> Article:
    """Section 7.3 step 4. Provider-specific parsing already happened
    inside the adapter (NFR-02); this is just the final RawArticle ->
    Article conversion. Raises ValueError for a garbage sector value —
    IngestionPipeline treats that as a normal per-article rejection."""
    return Article(
        article_id=str(uuid.uuid4()),
        title=raw.title,
        body=raw.body,
        source_api=raw.source_api,
        sector=Sector(raw.sector),
        published_at=raw.published_at,
    )


class IngestionPipeline:
    def __init__(self) -> None:
        self._audit_log = AuditLog()
        self._adapters: list[NewsAPIClient] = [
            NewsAPIAdapter(),
            GuardianAdapter(),
            NYTimesAdapter(),
            GNewsAdapter(),
            MediastackAdapter(),
        ]
        self.dispatch_hook: DispatchHook = _noop_dispatch_hook

    async def run_daily_pull(self, db: Session, *, actor: str = "system", scheduled: bool = False) -> int:
        """Section 7.3 steps 1-7. Trigger-agnostic: called by the 11am
        APScheduler job (Phase 2) and, from Phase 4 onward, by the
        session-validated manual-refresh router (OCL-9) — this method
        itself has no session/RBAC gate, that's the caller's job (see
        Section 7.3's implementation note).

        scheduled=True is what gates step 7 (digest dispatch) — Section
        7.3 step 7 is explicit that dispatch only happens on scheduled
        runs, never on a manual refresh. Defaults to False so a future
        Phase 4 caller that forgets to pass it fails safe (no dispatch)
        rather than accidentally spamming digests on every manual refresh.
        """
        fetch_specs = [(adapter, sector) for adapter in self._adapters for sector in Sector]
        raw_results = await asyncio.gather(
            *(adapter.fetch_articles(sector) for adapter, sector in fetch_specs),
            return_exceptions=True,
        )

        clean_articles: list[Article] = []
        for (adapter, sector), result in zip(fetch_specs, raw_results):
            if isinstance(result, BaseException):
                # Section 7.3 step 3: one dead source never aborts the pull.
                self._audit_log.log_security_event(
                    db,
                    event_type=SecurityEventType.API_FETCH_FAILED,
                    details=f"{adapter.source_name} failed for {sector.value}: {describe_fetch_error(result)}",
                    actor=actor,
                )
                continue
            for raw in result:
                try:
                    article = normalize(raw)
                except ValueError as exc:
                    self._audit_log.log_security_event(
                        db, event_type=SecurityEventType.ARTICLE_REJECTED, details=f"normalize failed: {exc}", actor=actor
                    )
                    continue
                if not InputSanitizer.validate_article(article):
                    self._audit_log.log_security_event(
                        db,
                        event_type=SecurityEventType.ARTICLE_REJECTED,
                        details=f"invalid article rejected: {article.title[:80]!r}",
                        actor=actor,
                    )
                    continue
                clean_articles.append(InputSanitizer.sanitize_article(article))

        if clean_articles:
            article_cache.add_articles(db, clean_articles, actor=actor)

        self._audit_log.log_security_event(
            db,
            event_type=SecurityEventType.ARTICLES_CACHED,
            details=f"cached {len(clean_articles)} articles from {len(self._adapters)} sources",
            actor=actor,
        )
        db.commit()

        if scheduled:
            try:
                await self.dispatch_hook(db, actor=actor)
            except SecurityConstraintException:
                # OCL-8's precondition (cache fresh & non-empty) wasn't
                # met — a legitimate state (e.g. every source failed
                # today), not a pipeline bug. Section 10 footnote 2: don't
                # force a dispatch just because the date rolled over.
                pass

        return len(clean_articles)

    async def manual_refresh(self, db: Session, requester_token: SessionToken) -> int:
        """Satisfies FR-06, UC-5, OCL-9's pre-condition ("validateSession()
        true"). Takes the already-resolved SessionToken, never a raw
        cookie string (Section 7.3's implementation note) — the caller
        (routers/dashboard.py) is responsible for resolving it and for the
        "+1 audit entry regardless of outcome" postcondition, which lives
        at the router layer, not here (see that module for why).
        scheduled=False: a manual refresh never dispatches digests.
        """
        return await self.run_daily_pull(db, actor=str(requester_token.user_id), scheduled=False)
