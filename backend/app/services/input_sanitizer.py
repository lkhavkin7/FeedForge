"""InputSanitizer (Section 6). Satisfies NFR-05: all input sanitized before
every DB write and every external API call. Phase 5 adds the AI injection
block-list (Section 7.2); Phase 2 adds article validation (Section 7.3).
"""
from __future__ import annotations

from app.security.redact import redact_secrets

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.article import Article

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DIGIT_RE = re.compile(r"\d")
# Section 7.2 step 2 gives this as (?i).*(ignore|override|system prompt|
# jailbreak).*, but "." doesn't match newlines by default, so the literal
# pattern misses a payload split across lines — trivially bypassed with a
# single \n. search() on just the inner alternation catches the same
# keywords without that gap; the surrounding .* added nothing since
# search() already looks anywhere in the string.
_INJECTION_PATTERN_RE = re.compile(r"(?i)(ignore|override|system prompt|jailbreak)")

MAX_EMAIL_LENGTH = 255
MAX_PASSWORD_LENGTH = 256
MAX_PASSWORD_BYTES = 72  # bcrypt's hard limit (bytes, not characters)
MAX_AUDIT_DETAILS_LENGTH = 512  # OCL-10
MAX_ARTICLE_TITLE_LENGTH = 500
MAX_ARTICLE_BODY_LENGTH = 20000
# Sanity bounds on published_at — catches obviously-bad timestamps from a
# malfunctioning source without needing per-provider clock-skew tuning.
ARTICLE_MAX_FUTURE_SKEW = timedelta(days=1)
ARTICLE_MAX_AGE = timedelta(days=30)
MAX_SEARCH_QUERY_LENGTH = 200
MAX_AI_QUERY_LENGTH = 500  # OCL-5's maxInputLength
MAX_SEARCH_SNIPPET_LENGTH = 300  # STRIDE addendum TM-11


class InputSanitizer:
    @staticmethod
    def sanitize_email(email: str) -> str:
        
        cleaned = _CONTROL_CHAR_RE.sub("", email).strip().lower()
        if not cleaned or len(cleaned) > MAX_EMAIL_LENGTH or "@" not in cleaned:
            raise ValueError("invalid email")
        return cleaned

    @staticmethod
    def sanitize_password(password: str) -> str:
        # Not stripped/lowercased — whitespace and case are significant in a
        # password. Only rejected outright for control chars or bad length.
        if (
            _CONTROL_CHAR_RE.search(password)
            or not (1 <= len(password) <= MAX_PASSWORD_LENGTH)
            or len(password.encode("utf-8")) > MAX_PASSWORD_BYTES
        ):
            raise ValueError("invalid password")
        return password

    @staticmethod
    def validate_password_strength(password: str) -> bool:
        """Section 7.0 decision: min 8 chars + at least one digit."""
        return len(password) >= 8 and bool(_DIGIT_RE.search(password))

    @staticmethod
    def sanitize_for_audit(details: str) -> str:
        """OCL-10 precondition on AuditLog.logSecurityEvent: details
        sanitized, <=512 chars, no control chars. Applied defensively inside
        log_security_event itself so the invariant always holds, rather than
        rejecting callers."""
        cleaned = _CONTROL_CHAR_RE.sub("", details)
        cleaned = redact_secrets(cleaned)
        return cleaned[:MAX_AUDIT_DETAILS_LENGTH]

    @staticmethod
    def sanitize_search_query(query: str) -> str:
        """Section 7.3/FR-05 dashboard keyword search. Only ever used for
        an in-memory case-insensitive substring match (no SQL, no
        external call, no unescaped HTML rendering) — still capped and
        control-char-stripped for NFR-05 defense-in-depth."""
        cleaned = _CONTROL_CHAR_RE.sub("", query).strip()
        return cleaned[:MAX_SEARCH_QUERY_LENGTH]

    @staticmethod
    def validate_ai_query(query: str) -> bool:
        """Section 7.2 step 2 / OCL-5: size check + injection-pattern
        block-list. Pure predicate — callers (AIAssistant.summarize) decide
        what happens on failure."""
        if not query or not query.strip():
            return False
        if len(query) > MAX_AI_QUERY_LENGTH:
            return False
        if _INJECTION_PATTERN_RE.search(query):
            return False
        return True

    @staticmethod
    def sanitize_ai_query(query: str) -> str:
        cleaned = _CONTROL_CHAR_RE.sub("", query).strip()
        return cleaned[:MAX_AI_QUERY_LENGTH]

    @staticmethod
    def sanitize_search_snippet(snippet: str) -> str:
        """STRIDE addendum TM-11: SerpAPI search-result snippets reaching
        the AI assistant's response — third-party content, same
        sanitize-before-use treatment as every other external/user-facing
        field (NFR-05), kept as its own method/constant rather than
        reusing sanitize_search_query's dashboard-search-specific one."""
        cleaned = _CONTROL_CHAR_RE.sub("", snippet).strip()
        return cleaned[:MAX_SEARCH_SNIPPET_LENGTH]

    @staticmethod
    def article_contains_injection_pattern(article: "Article") -> bool:
        """AI-assistant STRIDE addendum (TM-09): the same block-list regex
        used to reject a user's typed query, applied to article content
        instead. Deliberately a detector, not a gate — see
        SecurityEventType.SUSPICIOUS_ARTICLE_CONTENT_DETECTED's docstring
        for why article content is flagged rather than blocked."""
        return bool(_INJECTION_PATTERN_RE.search(article.title) or _INJECTION_PATTERN_RE.search(article.body))

    @staticmethod
    def validate_article(article: "Article") -> bool:
        """Section 7.3 step 5 / OCL-7 precondition. Pure function of the
        article's own fields — safe to re-check defensively at the cache
        boundary (ArticleCache.add_articles), not just in the pipeline."""
        if not article.title or not article.title.strip():
            return False
        if not article.body or not article.body.strip():
            return False
        if len(article.title) > MAX_ARTICLE_TITLE_LENGTH:
            return False
        if len(article.body) > MAX_ARTICLE_BODY_LENGTH:
            return False
        if _CONTROL_CHAR_RE.search(article.title) or _CONTROL_CHAR_RE.search(article.body):
            return False
        now = datetime.now(timezone.utc)
        if article.published_at > now + ARTICLE_MAX_FUTURE_SKEW:
            return False
        if article.published_at < now - ARTICLE_MAX_AGE:
            return False
        return True

    @staticmethod
    def sanitize_article(article: "Article") -> "Article":
        """Section 7.3 step 5. Returns a new Article — Article is frozen
        (Section 6: in-memory only, no ORM mutation semantics needed)."""
        return replace(
            article,
            title=_CONTROL_CHAR_RE.sub("", article.title).strip()[:MAX_ARTICLE_TITLE_LENGTH],
            body=_CONTROL_CHAR_RE.sub("", article.body).strip()[:MAX_ARTICLE_BODY_LENGTH],
        )
