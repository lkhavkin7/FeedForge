"""OCL-B3: AIAssistant::summarize() — pre: valid session + sanitized input;
post: non-empty result, +1 audit entry, systemPrompt unchanged.

"Valid session" is Security boundary 1's concern, enforced by the router's
get_current_user dependency (tested elsewhere) — this suite exercises the
service-layer contract summarize() itself is responsible for.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.article import Article
from app.models.audit import AuditEntry
from app.models.enums import Sector
from app.services.ai_assistant import AIAssistant


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


def _make_article() -> Article:
    return Article(
        article_id="oclb3-article",
        title="Astronomers detect new exoplanet in habitable zone",
        body="Follow-up observations will attempt to characterize the planet's atmosphere.",
        source_api="test",
        sector=Sector.SCIENCE,
        published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )


async def test_plain_summarize_contract(db):
    original_system_prompt = AIAssistant.SYSTEM_PROMPT
    assistant = AIAssistant()
    article = _make_article()

    before = _audit_count(db)
    result = await assistant.summarize(db, article=article, query=None, actor="1")
    after = _audit_count(db)

    assert result  # non-empty
    assert after - before == 1
    entry = db.execute(select(AuditEntry).order_by(AuditEntry.id.desc())).scalars().first()
    assert entry.type == "AI_SUMMARY_GENERATED"
    assert AIAssistant.SYSTEM_PROMPT == original_system_prompt


async def test_in_article_question_contract(db):
    """A query the article can actually answer — no SerpAPI fallback, so
    the base "+1 exactly" postcondition holds cleanly here too (the
    web-search-triggered path additionally writes SERP_SEARCH_TRIGGERED —
    a separate, legitimate operational entry, same split as OCL-9's
    manual-refresh gate; see ai_assistant.py's docstring)."""
    original_system_prompt = AIAssistant.SYSTEM_PROMPT
    assistant = AIAssistant()
    article = _make_article()

    before = _audit_count(db)
    result = await assistant.summarize(db, article=article, query="What will the observations characterize?", actor="1")
    after = _audit_count(db)

    assert result
    assert after - before == 1
    assert AIAssistant.SYSTEM_PROMPT == original_system_prompt
