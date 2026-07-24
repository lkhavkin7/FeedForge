"""Phase 8.2: guards against SYSTEM_PROMPT and INSUFFICIENT_ANSWER_MARKER
drifting apart again — a future edit to either string should break this
test rather than silently breaking FR-08's live-mode SerpAPI fallback.
"""
from __future__ import annotations

from app.adapters.gemini_client import INSUFFICIENT_ANSWER_MARKER
from app.services.ai_assistant import AIAssistant


def test_system_prompt_instructs_exact_insufficiency_marker():
    assert INSUFFICIENT_ANSWER_MARKER in AIAssistant.SYSTEM_PROMPT