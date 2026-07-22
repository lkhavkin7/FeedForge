"""OCL-8: EmailDigestService::dispatchDigests() — pre: cache fresh &
non-empty; post: exactly +1 audit entry with subscriber count.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models.account import UserAccount
from app.models.article import Article
from app.models.article_cache import article_cache
from app.models.audit import AuditEntry
from app.models.enums import AccountStatus, DeliveryMethod, Role, Sector
from app.models.subscription import SubscriptionPreference
from app.models.user import User
from app.security.guards import SecurityConstraintException
from app.services.email_digest_service import EmailDigestService


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


def _make_subscriber(db, email: str, sectors: list[str]) -> User:
    user = User(
        email=email,
        password_hash=User.hash_password("Password1", cost=4),
        role=Role.USER.value,
        account_status=AccountStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()
    db.add(UserAccount(user_id=user.id, delivery_method=DeliveryMethod.EMAIL.value))
    db.add(SubscriptionPreference(user_id=user.id, sectors=sectors, delivery_method=DeliveryMethod.EMAIL.value))
    db.flush()
    return user


async def test_dispatch_rejected_when_cache_empty(db):
    article_cache.purge()
    service = EmailDigestService()
    with pytest.raises(SecurityConstraintException):
        await service.dispatch_digests(db, actor="test")


async def test_dispatch_sends_only_to_subscribers_with_sectors_selected(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.adapters.sendgrid_client.OUTBOX_DIR", tmp_path)

    article_cache.purge()
    article = Article(
        article_id="ocl8-article",
        title="A valid headline",
        body="A sufficiently long and valid article body.",
        source_api="test",
        sector=Sector.TECHNOLOGY,
        published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    article_cache.add_articles(db, [article])
    db.commit()

    _make_subscriber(db, "ocl8-with-sector@example.com", [Sector.TECHNOLOGY.value])
    _make_subscriber(db, "ocl8-no-sector@example.com", [])
    db.commit()

    service = EmailDigestService()
    before = _audit_count(db)
    sent_count = await service.dispatch_digests(db, actor="test")
    after = _audit_count(db)

    assert sent_count == 1
    assert after - before == 1
    outbox_files = list(tmp_path.glob("*.html"))
    assert len(outbox_files) == 1
    assert "with-sector" in outbox_files[0].name
