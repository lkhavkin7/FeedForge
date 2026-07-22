"""OCL-6 (safe half, per Section 10 footnote 2): ArticleCache — cacheDate
!= today => articles empty. The over-strict full invariant (today implies
non-empty) is unsatisfiable pre-11am or on a day every adapter fails, so
only the purge-guarantee half is implemented/tested.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models.article import Article
from app.models.article_cache import ArticleCache
from app.models.enums import Sector


def _make_article(sector: Sector, title: str) -> Article:
    return Article(
        article_id="a1",
        title=title,
        body="Some sufficiently long article body text for validation purposes.",
        source_api="test",
        sector=sector,
        published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )


def test_fresh_cache_is_empty(db):
    cache = ArticleCache()
    assert cache.cache_date is None
    assert cache.get_articles() == []


def test_purge_clears_articles_and_date(db):
    cache = ArticleCache()
    cache.add_articles(db, [_make_article(Sector.TECHNOLOGY, "Title one")])
    db.commit()
    assert cache.get_articles() != []
    assert cache.cache_date is not None

    cache.purge()

    assert cache.cache_date is None
    assert cache.get_articles() == []


def test_stale_date_is_cleared_on_next_write(db):
    cache = ArticleCache()
    cache.add_articles(db, [_make_article(Sector.TECHNOLOGY, "Yesterday's title")])
    db.commit()
    # Simulate the date having rolled over without a purge in between.
    cache._cache_date = datetime.now(timezone.utc).date() - timedelta(days=1)

    cache.add_articles(db, [_make_article(Sector.BUSINESS, "Today's title")])
    db.commit()

    # The stale day's articles must be gone; only today's write remains.
    assert cache.get_articles(Sector.TECHNOLOGY) == []
    assert len(cache.get_articles(Sector.BUSINESS)) == 1
