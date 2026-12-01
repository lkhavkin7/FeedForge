"""One place that knows how to hide secrets in text.

Used by the log filter and by the audit sanitizer, so the two can't drift apart.
"""
from __future__ import annotations

import re

_SECRET_PARAM_RE = re.compile(
    r"(?i)([?&](?:api[-_]?key|access[-_]?key|token|secret)=)[^&\s\"']+"
)


def redact_secrets(text: str) -> str:
    """Replace the value of any secret-looking query parameter with REDACTED."""
    return _SECRET_PARAM_RE.sub(r"\1REDACTED", text)