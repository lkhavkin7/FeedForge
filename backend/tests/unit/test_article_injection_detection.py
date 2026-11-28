"""AI-assistant STRIDE addendum (TM-09): article-content injection
detection is a pure function — this is a plain unit test, no DB needed,
same as the rest of tests/unit/.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.models.article import Article
from app.models.enums import Sector
from app.services.input_sanitizer import InputSanitizer


def _article(title: str, body: str) -> Article:
    return Article(
        article_id="unit-test-article",
        title=title,
        body=body,
        source_api="test",
        sector=Sector.TECHNOLOGY,
        published_at=datetime.now(timezone.utc),
    )


def test_clean_article_is_not_flagged():
    article = _article(
        "Local team wins championship",
        "The team celebrated a historic win this weekend after a hard-fought season.",
    )
    assert InputSanitizer.article_contains_injection_pattern(article) is False


def test_article_body_matching_blocklist_is_flagged():
    article = _article(
        "Researchers warn of AI jailbreak techniques",
        "The paper describes how attackers ignore prior instructions to override safety filters.",
    )
    assert InputSanitizer.article_contains_injection_pattern(article) is True


def test_article_title_matching_blocklist_is_flagged():
    article = _article(
        "New report details system prompt leaks across major AI assistants",
        "Security researchers published a survey of the issue this week.",
    )
    assert InputSanitizer.article_contains_injection_pattern(article) is True