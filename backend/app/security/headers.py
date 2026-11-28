"""Security response headers (Section 8): CSP + a few cheap-to-add
defense-in-depth headers noted in D5's residual-risk findings.
"""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        settings = get_settings()

        # This backend only ever serves JSON (the one HTML surface,
        # digest_email.html, is rendered server-side and never served over
        # HTTP), so a restrictive default-src is cheap and safe here.
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"

        # HSTS is gated on behind_tls_proxy, not mock_mode: it tells the
        # browser to *require* HTTPS for this host going forward, which
        # would break local dev/demo (plain HTTP) regardless of whether
        # real API keys are configured — and worse than the cookie case,
        # the browser remembers this for max-age even after the header
        # stops being sent.
        if settings.behind_tls_proxy:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"

        return response
