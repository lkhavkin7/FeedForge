from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class ArticleOut(BaseModel):
    article_id: str
    title: str
    body: str
    source_api: str
    sector: str
    published_at: datetime


class ArticleListResponse(BaseModel):
    articles: list[ArticleOut]
    cache_date: date | None
    last_refreshed: datetime | None


class RefreshResponse(BaseModel):
    message: str
    articles_cached: int
