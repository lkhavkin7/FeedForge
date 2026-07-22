from __future__ import annotations

import httpx

from app.adapters.news.base import NewsAPIClient, RawArticle, parse_provider_datetime
from app.config import load_api_key
from app.models.enums import Sector


class NYTimesAdapter(NewsAPIClient):
    source_name = "nytimes"
    fixture_filename = "nytimes_sample.json"

    # NYTimes Top Stories API section names.
    SECTOR_SECTION = {
        Sector.TECHNOLOGY: "technology",
        Sector.BUSINESS: "business",
        Sector.SCIENCE: "science",
        Sector.POLITICS: "politics",
        Sector.HEALTH: "health",
        Sector.SPORTS: "sports",
        Sector.WORLD_NEWS: "world",
    }

    @property
    def api_key(self) -> str:
        return load_api_key("nytimes_api_key")

    async def _fetch_live(self, sector: Sector) -> list[RawArticle]:
        section = self.SECTOR_SECTION[sector]
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"https://api.nytimes.com/svc/topstories/v2/{section}.json",
                params={"api-key": self.api_key},
            )
            resp.raise_for_status()
            data = resp.json()
        return [
            RawArticle(
                title=a.get("title") or "",
                body=a.get("abstract") or "",
                sector=sector.value,
                source_api=self.source_name,
                published_at=parse_provider_datetime(a.get("published_date")),
                external_id=a.get("url") or "",
            )
            for a in data.get("results", [])[:10]
        ]
