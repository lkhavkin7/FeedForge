"""AIAssistant (Section 6/7.2). Satisfies FR-07, FR-08, MUC-2, OCL-5,
OCL-B3.

One method, summarize(), handles both FR-07 (query=None: summarize the
selected article) and FR-08 (query=<question>: answer a follow-up
question, falling back to SerpAPI when the article alone doesn't answer
it) — this matches OCL-5/OCL-B3 both naming `summarize()` specifically as
the method the injection-defense precondition and result/audit
postcondition apply to, rather than splitting into two differently-named
service methods.
"""
from __future__ import annotations

import hashlib

from sqlalchemy.orm import Session

from app.adapters.gemini_client import INSUFFICIENT_ANSWER_MARKER, GeminiClient
from app.adapters.serpapi_client import SerpAPIClient
from app.models.article import Article
from app.models.enums import SecurityEventType
from app.security import guards
from app.services.audit_log import AuditLog
from app.services.input_sanitizer import InputSanitizer

_INSUFFICIENT_MARKERS = (
    "don't have enough information",
    "not mentioned in the article",
    "cannot determine from the article",
    "i don't know",
)


class AIAssistant:
    # Fixed (Section 7.2 step 4, OCL-B3: "systemPrompt unchanged") — a
    # class-level constant, never reassigned anywhere in this codebase.
    #
    # Phase 8.2: live Gemini responses must use the same literal
    # insufficiency marker the mock path already returns, or
    # _needs_web_search()'s substring match never fires against a real
    # model (FR-08's SerpAPI fallback would silently never trigger).
    SYSTEM_PROMPT = (
        "You are FeedForge's news assistant. Answer strictly using the "
        "provided article. If the article does not contain the answer, "
        f'respond with exactly this sentence and nothing else: "{INSUFFICIENT_ANSWER_MARKER}"'
    )

    def __init__(self) -> None:
        self._audit_log = AuditLog()
        self._gemini = GeminiClient()
        self._serpapi = SerpAPIClient()

    async def summarize(self, db: Session, *, article: Article, query: str | None, actor: str) -> str:
        """Satisfies FR-07 (query=None), FR-08 (query=<question>), MUC-2,
        OCL-5, OCL-B3. Session validity is Security boundary 1's job
        (enforced by the router's get_current_user dependency), not
        re-checked here — matching how AuthService methods don't
        re-validate their own callers either.

        Exactly +1 audit entry (AI_SUMMARY_GENERATED) documents that a
        response was produced — the OCL-B3 postcondition this method is
        named against. When the web-search fallback also fires, that's a
        second, separate SERP_SEARCH_TRIGGERED entry documenting a
        different, additional fact (a live search happened) — the same
        "authorization entry vs. operational bookkeeping" split used for
        OCL-9's manual-refresh gate.
        """
        sanitized_query: str | None = None
        if query is not None:
            # Section 7.2 step 3: hash before logging, never store the raw
            # attempted payload.
            query_hash = hashlib.sha256(query.encode("utf-8")).hexdigest()
            guards.enforce(
                InputSanitizer.validate_ai_query(query),
                f"AI query rejected: injection pattern or size violation (query_hash={query_hash})",
                db=db,
                audit_log=self._audit_log,
                actor=actor,
                event_type=SecurityEventType.PROMPT_INJECTION_ATTEMPT,
            )
            sanitized_query = InputSanitizer.sanitize_ai_query(query)

        # STRIDE addendum TM-09: the query-level block-list above only ever
        # covered what the user typed. The article — sourced from 5
        # external APIs FeedForge doesn't control — flows into the exact
        # same Gemini prompt and was never scanned at all. Evidentiary,
        # not blocking (see SecurityEventType's docstring): a real news
        # article about AI jailbreaks is plausible content, not an attack,
        # so this can't reject the request the way a query match does.
        if InputSanitizer.article_contains_injection_pattern(article):
            self._audit_log.log_security_event(
                db,
                event_type=SecurityEventType.SUSPICIOUS_ARTICLE_CONTENT_DETECTED,
                details=f"article {article.article_id} matched the injection block-list pattern",
                actor=actor,
            )

        if sanitized_query is None:
            answer = await self._gemini.summarize(article, system_prompt=self.SYSTEM_PROMPT)
        else:
            answer = await self._gemini.answer(article, sanitized_query, system_prompt=self.SYSTEM_PROMPT)

        if sanitized_query is not None and self._needs_web_search(answer):
            snippets = await self._serpapi.search(sanitized_query)
            answer = self._augment_with_search(answer, snippets)
            self._audit_log.log_security_event(
                db,
                event_type=SecurityEventType.SERP_SEARCH_TRIGGERED,
                details=f"web search triggered for article {article.article_id}",
                actor=actor,
            )

        self._audit_log.log_security_event(
            db,
            event_type=SecurityEventType.AI_SUMMARY_GENERATED,
            details=f"AI response generated for article {article.article_id}",
            actor=actor,
        )
        db.commit()
        return answer

    def _needs_web_search(self, answer: str) -> bool:
        """Section 7.2 step 5 (FR-08)."""
        lowered = answer.lower()
        return any(marker in lowered for marker in _INSUFFICIENT_MARKERS)

    def _augment_with_search(self, answer: str, snippets: list[str]) -> str:
        """STRIDE addendum TM-11: snippets are third-party content (a live
        Google search via SerpAPI) reaching the response body — sanitized
        the same way every other external/user-adjacent field in this
        codebase is (NFR-05), even though the React frontend's default JSX
        escaping already prevents this from being an active XSS vector
        today. Defense-in-depth, not a reaction to a working exploit."""
        if not snippets:
            return answer
        cleaned = [InputSanitizer.sanitize_search_snippet(s) for s in snippets if s]
        if not cleaned:
            return answer
        joined = "\n".join(f"- {s}" for s in cleaned)
        return f"{answer}\n\nAdditional context from a web search:\n{joined}"