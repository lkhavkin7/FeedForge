"""In-process, in-memory IP-based rate limiter (Section 8 decision):
closes TM-01/TM-07 (lockout-as-DoS-weapon) independently of the
per-account failed-login counter — an attacker spraying login attempts
across many different target emails from one IP is capped here, before
account-level lockout logic even runs. A Redis-backed limiter is only
needed once the app runs on more than one instance (Future Work, Section
8) — in-memory is fine for a single process.
"""
from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["120/minute"],
    strategy="moving-window",
)


def enforce_default_limit(request: Request) -> None:
    """Applies the default limit to every route that has no @limiter.limit of its
    own. slowapi's middleware cannot do this: with the current FastAPI it fails to
    find the handler of routes added through include_router and skips them. A
    dependency runs after routing, so the endpoint is known. Decorated routes and
    @limiter.exempt routes are skipped by slowapi itself."""
    limiter._check_request_limit(request, request.scope.get("endpoint"), True)
