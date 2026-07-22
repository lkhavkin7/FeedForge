"""OCL-9: IngestionPipeline::manualRefresh() — pre: validateSession() true;
post: +1 audit entry regardless of outcome.

Section 10 footnote 3: this can only be tested through the actual HTTP
route (FastAPI TestClient), not by calling manual_refresh() directly —
the +1-regardless-of-outcome guarantee is enforced at the router layer
(Section 7.3's implementation note), which a direct service call bypasses.
"""
from __future__ import annotations

from sqlalchemy import select

from app.models.audit import AuditEntry


def _audit_count(db) -> int:
    return len(db.execute(select(AuditEntry)).scalars().all())


def test_refresh_denied_without_any_cookie_is_audited_exactly_once(client, db):
    before = _audit_count(db)
    resp = client.post("/dashboard/refresh")
    after = _audit_count(db)

    assert resp.status_code == 401
    assert after - before == 1


def test_refresh_denied_with_garbage_cookie_is_audited_exactly_once(client, db):
    client.cookies.set("session_token", "not-a-real-token")
    before = _audit_count(db)
    resp = client.post("/dashboard/refresh")
    after = _audit_count(db)

    assert resp.status_code == 401
    assert after - before == 1


def test_refresh_with_valid_session_writes_exactly_one_authorization_entry(client, db, monkeypatch):
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)

    register_resp = client.post("/register", json={"email": "ocl9@example.com", "password": "Password1"})
    assert register_resp.status_code == 201
    login_resp = client.post("/login", json={"email": "ocl9@example.com", "password": "Password1"})
    assert login_resp.status_code == 200

    before = _audit_count(db)
    resp = client.post("/dashboard/refresh")
    after = _audit_count(db)

    assert resp.status_code == 202

    # Exactly one REFRESH_TRIGGERED entry documents the authorization
    # decision itself — separate from however many ARTICLES_CACHED /
    # API_FETCH_FAILED entries the underlying pull writes for its own,
    # unrelated operational bookkeeping (Section 7.3 steps 3-6).
    new_entries = db.execute(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(after - before)).scalars().all()
    refresh_triggered = [e for e in new_entries if e.type == "REFRESH_TRIGGERED"]
    assert len(refresh_triggered) == 1
