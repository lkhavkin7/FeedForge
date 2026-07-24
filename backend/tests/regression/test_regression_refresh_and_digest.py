"""Regression stub: pins manual refresh (FR-06, UC-5, OCL-9) and digest
dispatch (FR-04, OCL-8) behavior. Extend this test, don't replace it, if
either flow changes.
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.account import UserAccount
from app.models.article_cache import article_cache
from app.models.audit import AuditEntry
from app.models.enums import AccountStatus, DeliveryMethod, Role, Sector
from app.models.subscription import SubscriptionPreference
from app.models.user import User
from app.services.email_digest_service import EmailDigestService


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


@pytest.mark.regression
def test_manual_refresh_caches_articles_without_dispatching_regression(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

    client.post("/register", json={"email": "regression-refresh@example.com", "password": "Password1"})
    login_resp = client.post("/login", json={"email": "regression-refresh@example.com", "password": "Password1"})
    assert login_resp.status_code == 200

    resp = client.post("/dashboard/refresh")
    assert resp.status_code == 202
    body = resp.json()
    assert body["articles_cached"] > 0
    assert not article_cache.is_stale()


@pytest.mark.regression
async def test_digest_dispatch_sends_to_subscribed_users_regression(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.adapters.sendgrid_client.OUTBOX_DIR", tmp_path)

    user = User(
        email="regression-digest@example.com",
        password_hash=User.hash_password("Password1", cost=4),
        role=Role.USER.value,
        account_status=AccountStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()
    db.add(UserAccount(user_id=user.id, delivery_method=DeliveryMethod.EMAIL.value))
    db.add(SubscriptionPreference(user_id=user.id, sectors=[Sector.TECHNOLOGY.value], delivery_method=DeliveryMethod.EMAIL.value))
    db.commit()

    article_cache.purge()
    from datetime import datetime, timedelta, timezone

    from app.models.article import Article

    article_cache.add_articles(
        db,
        [
            Article(
                article_id="regression-digest-article",
                title="A valid regression-test headline",
                body="A sufficiently long and valid article body for the digest.",
                source_api="test",
                sector=Sector.TECHNOLOGY,
                published_at=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        ],
    )
    db.commit()

    service = EmailDigestService()
    before = _audit_count(db)
    sent_count = await service.dispatch_digests(db, actor="test")
    after = _audit_count(db)

    assert sent_count == 1
    assert after - before == 1
    assert list(tmp_path.glob("*.html"))