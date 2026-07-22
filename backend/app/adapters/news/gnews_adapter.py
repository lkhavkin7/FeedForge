from __future__ import annotations

import httpx

from app.adapters.news.base import NewsAPIClient, RawArticle, parse_provider_datetime
from app.config import load_api_key
from app.models.enums import Sector


class GNewsAdapter(NewsAPIClient):
    source_name = "gnews"
    fixture_filename = "gnews_sample.json"

    SECTOR_TOPIC = {
        Sector.TECHNOLOGY: "technology",
        Sector.BUSINESS: "business",
        Sector.SCIENCE: "science",
        Sector.POLITICS: "nation",  # GNews has no "politics" topic; "nation" is closest
        Sector.HEALTH: "health",
        Sector.SPORTS: "sports",
        Sector.WORLD_NEWS: "world",
    }

    @property
    def api_key(self) -> str:
        return load_api_key("gnews_api_key")

    async def _fetch_live(self, sector: Sector) -> list[RawArticle]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://gnews.io/api/v4/top-headlines",
                params={
                    "topic": self.SECTOR_TOPIC[sector],
                    "lang": "en",
                    "max": 10,
                    "apikey": self.api_key,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return [
            RawArticle(
                title=a.get("title") or "",
                body=a.get("description") or "",
                sector=sector.value,
                source_api=self.source_name,
                published_at=parse_provider_datetime(a.get("publishedAt")),
                external_id=a.get("url") or "",
            )
            for a in data.get("articles", [])
        ]
