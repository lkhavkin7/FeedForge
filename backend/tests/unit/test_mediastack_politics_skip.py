"""Phase 10.4: Mediastack has no "politics" category (WORLD_NEWS already
maps to "general"), so a POLITICS pull is skipped entirely rather than
silently duplicating world-news content under a politics label.
"""
from __future__ import annotations

from app.adapters.news.mediastack_adapter import MediastackAdapter
from app.models.enums import Sector


async def test_politics_sector_returns_no_articles():
    adapter = MediastackAdapter()
    articles = await adapter.fetch_articles(Sector.POLITICS)
    assert articles == []


async def test_other_sectors_still_return_fixture_articles():
    adapter = MediastackAdapter()
    articles = await adapter.fetch_articles(Sector.WORLD_NEWS)
    assert len(articles) > 0