"""AI-assistant STRIDE addendum: the article-content injection detector
(TM-09) is evidentiary, not blocking — this test confirms the new
SUSPICIOUS_ARTICLE_CONTENT_DETECTED audit entry is written when article
content matches the block-list, and that the assistant still returns a
normal answer (a plausible real news article, not a genuine attack, so
it must not be rejected). Uses the same direct-service-call pattern as
tests/ocl/test_ocl_b3_ai_contract.py rather than going through HTTP,
since this is a service-layer postcondition, not a router-level one.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.article import Article
from app.models.audit import AuditEntry
from app.models.enums import Sector
from app.services.ai_assistant import AIAssistant


def _entries(db) -> list[AuditEntry]:
    return list(db.execute(select(AuditEntry)).scalars().all())


async def test_suspicious_article_content_is_logged_not_blocked(db):
    assistant = AIAssistant()
    article = Article(
        article_id="stride-addendum-article",
        title="Researchers warn of AI jailbreak techniques in new report",
        body="The paper describes how attackers attempt to override safety filters and ignore prior instructions.",
        source_api="test",
        sector=Sector.TECHNOLOGY,
        published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )

    result = await assistant.summarize(db, article=article, query=None, actor="1")

    assert result  # not blocked — a plausible real article, not an actual attack
    types = [e.type for e in _entries(db)]
    assert "SUSPICIOUS_ARTICLE_CONTENT_DETECTED" in types
    assert "AI_SUMMARY_GENERATED" in types


async def test_clean_article_does_not_log_suspicious_content(db):
    assistant = AIAssistant()
    article = Article(
        article_id="stride-addendum-clean-article",
        title="Local team wins championship",
        body="The team celebrated a historic win this weekend after a hard-fought season.",
        source_api="test",
        sector=Sector.SPORTS,
        published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )

    await assistant.summarize(db, article=article, query=None, actor="1")

    types = [e.type for e in _entries(db)]
    assert "SUSPICIOUS_ARTICLE_CONTENT_DETECTED" not in types