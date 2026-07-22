"""OCL-7: ArticleCache::addArticles() — pre: every article passed
validateArticle()."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.models.article import Article
from app.models.article_cache import ArticleCache
from app.models.enums import Sector
from app.security.guards import SecurityConstraintException


def test_valid_articles_accepted(db):
    cache = ArticleCache()
    article = Article(
        article_id="a1",
        title="A valid headline",
        body="A sufficiently long and valid article body.",
        source_api="test",
        sector=Sector.SCIENCE,
        published_at=datetime.now(timezone.utc) - timedelta(hours=2),
    )
    cache.add_articles(db, [article])
    db.commit()
    assert len(cache.get_articles(Sector.SCIENCE)) == 1


def test_invalid_article_rejected_and_not_cached(db):
    cache = ArticleCache()
    invalid = Article(
        article_id="a2",
        title="",  # fails validate_article: empty title
        body="",
        source_api="test",
        sector=Sector.SCIENCE,
        published_at=datetime.now(timezone.utc),
    )
    with pytest.raises(SecurityConstraintException):
        cache.add_articles(db, [invalid])
    assert cache.get_articles(Sector.SCIENCE) == []


def test_one_bad_article_rejects_the_whole_batch(db):
    """OCL-7's precondition binds the whole add_articles() call — a mixed
    valid/invalid batch is rejected wholesale, not partially applied. The
    per-article skip-and-continue behavior (Section 7.3 step 5) lives in
    IngestionPipeline, upstream of this gate."""
    cache = ArticleCache()
    valid = Article(
        article_id="a3",
        title="A valid headline",
        body="A sufficiently long and valid article body.",
        source_api="test",
        sector=Sector.SCIENCE,
        published_at=datetime.now(timezone.utc) - timedelta(hours=2),
    )
    invalid = Article(
        article_id="a4",
        title="x" * 501,  # exceeds MAX_ARTICLE_TITLE_LENGTH
        body="A sufficiently long and valid article body.",
        source_api="test",
        sector=Sector.SCIENCE,
        published_at=datetime.now(timezone.utc),
    )
    with pytest.raises(SecurityConstraintException):
        cache.add_articles(db, [valid, invalid])
    assert cache.get_articles(Sector.SCIENCE) == []
