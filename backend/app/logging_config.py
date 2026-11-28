"""Structured logging (Section 8's "structured logging" hardening item).
Configures the root logger with a consistent, greppable format instead of
ad-hoc print() calls scattered across the codebase.
"""
from __future__ import annotations

import logging
import re
import sys

# httpx's own request logger writes the full request URL at INFO level on
# every call, including any query-string secret. Guardian, NYTimes, GNews,
# and SerpAPI's APIs only support the key as a URL param (no header
# alternative), so without this filter every one of those keys ends up in
# stdout/container logs on every single request.
_SECRET_PARAM_RE = re.compile(r"(?i)([?&](?:api[-_]?key|access[-_]?key|token|secret)=)[^&\s\"']+")


class _RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _SECRET_PARAM_RE.sub(r"\1REDACTED", record.getMessage())
        record.args = ()
        return True


def configure_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s level=%(levelname)s logger=%(name)s msg=%(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    handler.addFilter(_RedactSecretsFilter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)