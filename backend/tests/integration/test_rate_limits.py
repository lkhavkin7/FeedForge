"""17.3 rate limiting: default limit, exempt health check, tight limit on manual refresh."""
from __future__ import annotations

from app.security.rate_limit import limiter


def test_default_limit_applies_to_ordinary_endpoints(client):
    limiter.reset()
    statuses = [client.get("/account/me").status_code for _ in range(130)]
    assert statuses[0] == 401
    assert 429 in statuses


def test_health_is_exempt_from_the_default_limit(client):
    limiter.reset()
    statuses = [client.get("http://testserver/health").status_code for _ in range(130)]
    assert set(statuses) == {200}


def test_manual_refresh_has_a_tight_limit(client):
    limiter.reset()
    statuses = [client.post("/dashboard/refresh").status_code for _ in range(5)]
    assert statuses[:3] == [401, 401, 401]
    assert 429 in statuses[3:]