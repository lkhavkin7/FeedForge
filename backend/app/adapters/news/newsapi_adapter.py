from __future__ import annotations

import httpx

from app.adapters.news.base import NewsAPIClient, RawArticle, parse_provider_datetime
from app.config import load_api_key
from app.models.enums import Sector


class NewsAPIAdapter(NewsAPIClient):
    source_name = "newsapi"
    fixture_filename = "newsapi_sample.json"

    # /v2/everything keyword search — /top-headlines' category list has no
    # direct politics/world_news equivalent, so all sectors go through the
    # same query-based endpoint for consistency.
    SECTOR_QUERY = {
        Sector.TECHNOLOGY: "technology",
        Sector.BUSINESS: "business",
        Sector.SCIENCE: "science",
        Sector.POLITICS: "politics",
        Sector.HEALTH: "health",
        Sector.SPORTS: "sports",
        Sector.WORLD_NEWS: "world news",
    }

    @property
    def api_key(self) -> str:
        return load_api_key("newsapi_key")

    async def _fetch_live(self, sector: Sector) -> list[RawArticle]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://newsapi.org/v2/everything",
                params={
                    "q": self.SECTOR_QUERY[sector],
                    "language": "en",
                    "sortBy": "publishedAt",
                    "pageSize": 10,
                },
                headers={"X-Api-Key": self.api_key},
            )
            resp.raise_for_status()
            data = resp.json()
        return [
            RawArticle(
                title=a.get("title") or "",
                body=a.get("description") or a.get("content") or "",
                sector=sector.value,
                source_api=self.source_name,
                published_at=parse_provider_datetime(a.get("publishedAt")),
                external_id=a.get("url") or "",
            )
            for a in data.get("articles", [])
        ]
