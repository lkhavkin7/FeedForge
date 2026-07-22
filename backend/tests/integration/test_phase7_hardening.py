"""Phase 7 DoD: Section 8 security checklist closed out. Covers the two
items that are actually observable over HTTP — security headers and the
per-IP rate limiter on /login. The rest of the checklist (password
storage, lockout, timing defense, session lifecycle, RBAC, audit log,
data minimization) was already covered phase-by-phase and re-verified via
tests/ocl.
"""
from __future__ import annotations

from app.security.rate_limit import limiter


def test_security_headers_present(client, db):
    resp = client.get("/health")
    assert resp.headers.get("content-security-policy") == "default-src 'self'"
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "no-referrer"
    # HSTS is intentionally absent under MOCK_MODE=true (see
    # security/headers.py) — asserting its absence here catches an
    # accidental removal of that gate, which would break local dev.
    assert "strict-transport-security" not in resp.headers


def test_login_is_rate_limited_per_ip(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)
    limiter.reset()

    statuses = [
        client.post("/login", json={"email": "nobody@example.com", "password": "whatever1"}).status_code
        for _ in range(15)
    ]

    assert 429 in statuses
    # Everything before the limit kicks in should be a normal auth
    # rejection (401), not something the limiter interfered with early.
    assert statuses[0] == 401
