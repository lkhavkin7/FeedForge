"""GeminiClient (Section 9). Single-point integration — hard-fails at
construction if MOCK_MODE=false and no key is set. A thin transport layer:
the fixed system prompt is owned by AIAssistant (Section 7.2 step 4,
OCL-B3) and passed in, not hardcoded here.
"""
from __future__ import annotations

import re

from app.config import get_settings, load_api_key
from app.models.article import Article

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_QUERY_WORD_RE = re.compile(r"[a-z]{4,}")

# Section 9: mock mode returns a fixed set of canned answers. This exact
# marker also drives AIAssistant._needs_web_search()'s heuristic below.
INSUFFICIENT_ANSWER_MARKER = "I don't have enough information in this article to answer that."


class GeminiClient:
    def __init__(self) -> None:
        self._settings = get_settings()
        if not self._settings.mock_mode and not load_api_key("gemini_api_key"):
            raise RuntimeError(
                "GEMINI_API_KEY is required when MOCK_MODE=false — single-point "
                "integrations hard-fail at startup rather than silently mock (Section 9)."
            )

    async def summarize(self, article: Article, *, system_prompt: str) -> str:
        if self._settings.mock_mode or not load_api_key("gemini_api_key"):
            return self._mock_summarize(article)
        return await self._live_generate(
            f"{system_prompt}\n\nArticle title: {article.title}\nArticle body: {article.body}\n\n"
            "Summarize this article in 2-3 sentences."
        )

    async def answer(self, article: Article, query: str, *, system_prompt: str) -> str:
        if self._settings.mock_mode or not load_api_key("gemini_api_key"):
            return self._mock_answer(article, query)
        return await self._live_generate(
            f"{system_prompt}\n\nArticle title: {article.title}\nArticle body: {article.body}\n\n"
            f"Question: {query}"
        )

    def _mock_summarize(self, article: Article) -> str:
        """Section 9: naive extractive summary — first + last sentence."""
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(article.body) if s.strip()]
        if len(sentences) <= 2:
            return article.body
        return f"{sentences[0]} {sentences[-1]}"

    def _mock_answer(self, article: Article, query: str) -> str:
        """Section 9: a fixed set of canned answers. A naive keyword-overlap
        heuristic decides which canned answer applies, so the demo
        genuinely exercises both the in-article and needs-web-search paths
        (FR-08) rather than always returning the same text."""
        query_words = set(_QUERY_WORD_RE.findall(query.lower()))
        article_text = f"{article.title} {article.body}".lower()
        if any(word in article_text for word in query_words):
            return f"Based on the article: {article.body}"
        return INSUFFICIENT_ANSWER_MARKER

    async def _live_generate(self, prompt: str) -> str:
        """Real Gemini API call — Section 0.4's one-env-var swap.
        The key goes in the x-goog-api-key header, not a ?key= query
        param: Google's newer "auth key" format (the AQ.-prefixed keys
        AI Studio now issues by default) is only accepted via the
        header, unlike the older Standard-key convention this used to
        follow (see ai.google.dev/gemini-api/docs/generate-content/api-key)."""
        import httpx

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent",
                headers={"x-goog-api-key": load_api_key("gemini_api_key")},
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            resp.raise_for_status()
            data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
