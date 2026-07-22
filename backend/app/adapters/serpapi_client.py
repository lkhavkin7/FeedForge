"""SerpAPIClient (Section 9). Single-point integration — hard-fails at
construction if MOCK_MODE=false and no key is set.
"""
from __future__ import annotations

from app.config import get_settings, load_api_key


class SerpAPIClient:
    def __init__(self) -> None:
        self._settings = get_settings()
        if not self._settings.mock_mode and not load_api_key("serpapi_key"):
            raise RuntimeError(
                "SERPAPI_KEY is required when MOCK_MODE=false — single-point "
                "integrations hard-fail at startup rather than silently mock (Section 9)."
            )

    async def search(self, query: str) -> list[str]:
        if self._settings.mock_mode or not load_api_key("serpapi_key"):
            return self._mock_search(query)
        return await self._live_search(query)

    def _mock_search(self, query: str) -> list[str]:
        """Section 9: 2-3 canned search result snippets."""
        return [
            f"Web result: recent coverage related to \"{query}\" (mock SerpAPI snippet).",
            f"Web result: background context on \"{query}\" from a general news search (mock).",
        ]

    async def _live_search(self, query: str) -> list[str]:
        """Real SerpAPI call — unverified (Section 16: no real API keys
        exist yet)."""
        import httpx

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://serpapi.com/search",
                params={"q": query, "engine": "google", "num": 3, "api_key": load_api_key("serpapi_key")},
            )
            resp.raise_for_status()
            data = resp.json()
        return [r["snippet"] for r in data.get("organic_results", [])[:3] if r.get("snippet")]
