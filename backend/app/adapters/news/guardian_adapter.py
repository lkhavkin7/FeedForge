from __future__ import annotations

import httpx

from app.adapters.news.base import NewsAPIClient, RawArticle, parse_provider_datetime
from app.config import load_api_key
from app.models.enums import Sector


class GuardianAdapter(NewsAPIClient):
    source_name = "guardian"
    fixture_filename = "guardian_sample.json"

    SECTOR_SECTION = {
        Sector.TECHNOLOGY: "technology",
        Sector.BUSINESS: "business",
        Sector.SCIENCE: "science",
        Sector.POLITICS: "politics",
        Sector.HEALTH: "society",  # the Guardian has no standalone "health" section
        Sector.SPORTS: "sport",
        Sector.WORLD_NEWS: "world",
    }

    @property
    def api_key(self) -> str:
        return load_api_key("guardian_api_key")

    async def _fetch_live(self, sector: Sector) -> list[RawArticle]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://content.guardianapis.com/search",
                params={
                    "section": self.SECTOR_SECTION[sector],
                    "order-by": "newest",
                    "page-size": 10,
                    "show-fields": "trailText",
                    "api-key": self.api_key,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        results = data.get("response", {}).get("results", [])
        return [
            RawArticle(
                title=a.get("webTitle") or "",
                body=(a.get("fields") or {}).get("trailText") or a.get("webTitle") or "",
                sector=sector.value,
                source_api=self.source_name,
                published_at=parse_provider_datetime(a.get("webPublicationDate")),
                external_id=a.get("id") or a.get("webUrl") or "",
            )
            for a in results
        ]
