"""EmailDigestService (Section 6/7.3 step 7). Satisfies FR-04, NFR-01,
OCL-8.
"""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.sendgrid_client import SendGridClient
from app.models.account import UserAccount
from app.models.article_cache import article_cache
from app.models.enums import AccountStatus, DeliveryMethod, Sector, SecurityEventType
from app.models.subscription import SubscriptionPreference
from app.models.user import User
from app.security import guards
from app.services.audit_log import AuditLog

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=select_autoescape(["html"]))


class EmailDigestService:
    def __init__(self) -> None:
        self._audit_log = AuditLog()
        self._sendgrid = SendGridClient()

    async def dispatch_digests(self, db: Session, *, actor: str = "system") -> int:
        """Satisfies OCL-8: pre: cache fresh & non-empty; post: exactly +1
        audit entry with subscriber count. Called only from scheduled runs
        (Section 7.3 step 7) — IngestionPipeline is responsible for not
        invoking this on a manual refresh.
        """
        guards.enforce(
            not article_cache.is_stale() and bool(article_cache.get_articles()),
            "dispatch_digests called with a stale or empty cache",
            db=db,
            audit_log=self._audit_log,
            actor=actor,
        )

        subscribers = self._get_email_subscribers(db)
        sent_count = 0
        for user, preference in subscribers:
            sectors = preference.get_sectors()
            if not sectors:
                # Nothing selected yet (e.g. right after registration) —
                # nothing to deliver. Doesn't count toward the dispatched
                # total, and isn't an error (FR-02: subscription is opt-in).
                continue
            html = self._format_digest(user, sectors)
            await self._sendgrid.send_email(to=user.email, subject="Your FeedForge Daily Digest", html=html)
            sent_count += 1

        self._audit_log.log_security_event(
            db,
            event_type=SecurityEventType.DIGEST_DISPATCHED,
            details=f"dispatched digest to {sent_count} subscribers",
            actor=actor,
        )
        db.commit()
        return sent_count

    def _get_email_subscribers(self, db: Session) -> list[tuple[User, SubscriptionPreference]]:
        # UserAccount.delivery_method is the filter of record — see
        # models/account.py's docstring on the field appearing on both
        # UserAccount and SubscriptionPreference.
        stmt = (
            select(User, SubscriptionPreference)
            .join(UserAccount, UserAccount.user_id == User.id)
            .join(SubscriptionPreference, SubscriptionPreference.user_id == User.id)
            .where(
                UserAccount.delivery_method == DeliveryMethod.EMAIL.value,
                User.account_status == AccountStatus.ACTIVE.value,
            )
        )
        return list(db.execute(stmt).all())

    def _format_digest(self, user: User, sectors: list[Sector]) -> str:
        """format_digest() — Section 7.3 step 7."""
        sector_groups = []
        for sector in sectors:
            articles = article_cache.get_articles(sector)
            if not articles:
                continue
            sector_groups.append(
                {
                    "sector": sector.value,
                    "articles": [
                        {
                            "title": a.title,
                            "body": a.body,
                            "source_api": a.source_api,
                            "published_at": a.published_at.strftime("%Y-%m-%d %H:%M UTC"),
                        }
                        for a in articles
                    ],
                }
            )
        template = _env.get_template("digest_email.html")
        return template.render(user_email=user.email, date=article_cache.cache_date, sector_groups=sector_groups)
