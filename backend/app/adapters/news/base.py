"""NewsAPIClient abstract base (Section 6/9). Each concrete adapter owns
its provider's response shape internally and exposes a uniform
fetch_articles(sector) -> list[RawArticle] interface — that uniformity is
what makes the pipeline extensible without core changes (NFR-02): adding a
6th source later means adding one adapter file, not touching
IngestionPipeline.
"""
from __future__ import annotations

import json
import httpx
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import get_settings
from app.models.enums import Sector

FIXTURES_DIR = Path(__file__).resolve().parents[3] / "fixtures"


@dataclass
class RawArticle:
    """Provider-agnostic shape each adapter normalizes its own API response
    into, before IngestionPipeline.normalize() turns it into an Article."""

    title: str
    body: str
    sector: str
    source_api: str
    published_at: datetime
    external_id: str


def parse_provider_datetime(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)

def describe_fetch_error(exc: BaseException) -> str:
    """A short, safe description of a failed fetch for the audit log.

    httpx's HTTPStatusError text includes the full request URL, which for
    several providers contains the API key. Log only what we need.
    """
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    return type(exc).__name__


class NewsAPIClient(ABC):
    source_name: str
    fixture_filename: str

    def __init__(self) -> None:
        self._settings = get_settings()
        self._fixture_cache: list[dict] | None = None

    @property
    @abstractmethod
    def api_key(self) -> str: ...

    async def fetch_articles(self, sector: Sector) -> list[RawArticle]:
        """Section 9: MOCK_MODE=true, or a missing key even with
        MOCK_MODE=false, degrades gracefully to fixture data for this one
        source only — never a hard failure. (Hard-fail-on-missing-key is
        reserved for the single-point integrations: Gemini/SerpAPI/
        SendGrid, which have no redundant fallback.)
        """
        if self._settings.mock_mode or not self.api_key:
            return self._fetch_mock(sector)
        return await self._fetch_live(sector)

    def _fetch_mock(self, sector: Sector) -> list[RawArticle]:
        if self._fixture_cache is None:
            path = FIXTURES_DIR / self.fixture_filename
            with open(path, encoding="utf-8") as f:
                self._fixture_cache = json.load(f)["articles"]
        # Fixtures store "hours_ago" rather than an absolute published_at:
        # baking a fixed timestamp into a committed JSON file would make it
        # fail InputSanitizer.validate_article()'s freshness check the
        # moment more than ARTICLE_MAX_AGE has passed since generation.
        # Computing "now - hours_ago" at fetch time keeps mock articles
        # perpetually fresh, which is what a demo/mock source should do.
        now = datetime.now(timezone.utc)
        return [
            RawArticle(
                title=a["title"],
                body=a["body"],
                sector=a["sector"],
                source_api=self.source_name,
                published_at=now - timedelta(hours=a.get("hours_ago", 1)),
                external_id=a["external_id"],
            )
            for a in self._fixture_cache
            if a["sector"] == sector.value
        ]

    @abstractmethod
    async def _fetch_live(self, sector: Sector) -> list[RawArticle]:
        """Real HTTP integration against each provider's public API —
        Section 0.4's "one-env-var swap away from real credentials"
        promise. Written in good faith against each provider's documented
        API shape but unverified against a live endpoint (Section 16: no
        real API keys exist yet) — treat as a Phase 8 cutover starting
        point, not a guarantee.
        """
        ...
