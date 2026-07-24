from __future__ import annotations

import httpx

from app.adapters.news.base import NewsAPIClient, RawArticle, parse_provider_datetime
from app.config import load_api_key
from app.models.enums import Sector


class MediastackAdapter(NewsAPIClient):
    source_name = "mediastack"
    fixture_filename = "mediastack_sample.json"

    SECTOR_CATEGORY = {
        Sector.TECHNOLOGY: "technology",
        Sector.BUSINESS: "business",
        Sector.SCIENCE: "science",
        # Mediastack has no "politics" category — WORLD_NEWS already maps
        # to "general", so a POLITICS pull would return identical results
        # for a second API call. Phase 10.4: skip this sector entirely
        # (fetch_articles override below) rather than silently duplicate
        # world-news content under a politics label.
        Sector.HEALTH: "health",
        Sector.SPORTS: "sports",
        Sector.WORLD_NEWS: "general",
    }

    @property
    def api_key(self) -> str:
        return load_api_key("mediastack_api_key")

    async def fetch_articles(self, sector: Sector) -> list[RawArticle]:
        if sector is Sector.POLITICS:
            return []
        return await super().fetch_articles(sector)

    async def _fetch_live(self, sector: Sector) -> list[RawArticle]:
        # NFR-04 requires TLS; Mediastack's free tier has historically only
        # supported plain HTTP for the /v1/news endpoint (paid tiers get
        # HTTPS). Defaulting to https here on principle — if the free tier
        # rejects it, that's a Phase 8 real-credentials-cutover finding,
        # not something to silently downgrade to HTTP for.
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://api.mediastack.com/v1/news",
                params={
                    "categories": self.SECTOR_CATEGORY[sector],
                    "languages": "en",
                    "limit": 10,
                    "access_key": self.api_key,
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
                published_at=parse_provider_datetime(a.get("published_at")),
                external_id=a.get("url") or "",
            )
            for a in data.get("data", [])
        ]
