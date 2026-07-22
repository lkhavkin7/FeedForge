"""InputSanitizer (Section 6). Satisfies NFR-05: all input sanitized before
every DB write and every external API call. Phase 1 only needs the
register/login and audit-detail paths; Phase 5 adds the AI injection
block-list (Section 7.2), Phase 2 adds article validation (Section 7.3).
"""
from __future__ import annotations

import re

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DIGIT_RE = re.compile(r"\d")

MAX_EMAIL_LENGTH = 255
MAX_PASSWORD_LENGTH = 256
MAX_AUDIT_DETAILS_LENGTH = 512  # OCL-10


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
        if _CONTROL_CHAR_RE.search(password) or not (1 <= len(password) <= MAX_PASSWORD_LENGTH):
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
        return cleaned[:MAX_AUDIT_DETAILS_LENGTH]
