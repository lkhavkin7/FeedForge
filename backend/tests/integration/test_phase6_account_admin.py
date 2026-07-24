"""Phase 6 DoD: admin-only routes reject non-admins with 403;
password/email change invalidates+reissues the session; deactivation is
irreversible via any user route.
"""
from __future__ import annotations

from sqlalchemy import select

from app.models.audit import AuditEntry
from app.models.enums import AccountStatus, Role
from app.models.user import User
from app.services.auth_service import AuthService


def _register_and_login(client, email: str, password: str = "Password1") -> None:
    reg = client.post("/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    login = client.post("/login", json={"email": email, "password": password})
    assert login.status_code == 200


def _patch_fast_auth(monkeypatch) -> None:
    monkeypatch.setattr("app.services.auth_service.settings.bcrypt_cost", 4)
    monkeypatch.setattr("app.services.auth_service.FIXED_AUTH_DELAY_SECONDS", 0.0)


def test_admin_route_rejects_non_admin_with_403(client, db, monkeypatch):
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase6-user@example.com")

    resp = client.get("/admin/audit-log")
    assert resp.status_code == 403


def test_admin_route_allows_admin(client, db, monkeypatch):
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase6-admin@example.com")

    user = db.execute(select(User).where(User.email == "phase6-admin@example.com")).scalar_one()
    user.role = Role.ADMIN.value
    db.commit()

    resp = client.get("/admin/audit-log")
    assert resp.status_code == 200
    assert "entries" in resp.json()


def test_password_change_invalidates_old_session_and_reissues(client, db, monkeypatch):
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase6-pwchange@example.com")
    old_cookie = client.cookies.get("session_token")

    resp = client.post(
        "/account/change-password",
        json={"current_password": "Password1", "new_password": "NewPassword2"},
    )
    assert resp.status_code == 200
    new_cookie = client.cookies.get("session_token")
    assert new_cookie is not None
    assert new_cookie != old_cookie

    # The freshly-issued session works.
    assert client.get("/dashboard/articles").status_code == 200

    # The old token, replayed manually, must be rejected — change_password
    # bulk-invalidates every session, including the one that made the
    # request (Section 7.5).
    client.cookies.set("session_token", old_cookie)
    assert client.get("/dashboard/articles").status_code == 401


def test_list_users_rejects_non_admin_with_403(client, db, monkeypatch):
    """Phase 10.1 DoD."""
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase10-user@example.com")

    resp = client.get("/admin/users")
    assert resp.status_code == 403


def test_admin_can_find_user_by_partial_email_match(client, db, monkeypatch):
    """Phase 10.1 DoD."""
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase10-admin@example.com")

    admin = db.execute(select(User).where(User.email == "phase10-admin@example.com")).scalar_one()
    admin.role = Role.ADMIN.value
    db.commit()

    client.post("/register", json={"email": "phase10-target@example.com", "password": "Password1"})

    resp = client.get("/admin/users", params={"email": "phase10-target"})
    assert resp.status_code == 200
    users = resp.json()["users"]
    assert len(users) == 1
    assert users[0]["email"] == "phase10-target@example.com"
    assert "id" in users[0] and "role" in users[0] and "account_status" in users[0]


def test_password_change_audit_entry_records_ip(client, db, monkeypatch):
    """Phase 10.2 DoD: change-password's audit entry no longer hardcodes
    ip=None — TestClient requests carry a real client IP."""
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase10-pwchange-ip@example.com")

    resp = client.post(
        "/account/change-password",
        json={"current_password": "Password1", "new_password": "NewPassword2"},
    )
    assert resp.status_code == 200

    entry = db.execute(
        select(AuditEntry).where(AuditEntry.type == "PASSWORD_CHANGED").order_by(AuditEntry.id.desc())
    ).scalars().first()
    assert entry is not None
    assert entry.ip is not None


def test_email_change_audit_entry_records_ip(client, db, monkeypatch):
    """Phase 10.2 DoD: change-email's audit entry no longer hardcodes
    ip=None either."""
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase10-emailchange-ip@example.com")

    resp = client.post(
        "/account/change-email",
        json={"current_password": "Password1", "new_email": "phase10-emailchange-ip-new@example.com"},
    )
    assert resp.status_code == 200

    entry = db.execute(
        select(AuditEntry).where(AuditEntry.type == "EMAIL_CHANGED").order_by(AuditEntry.id.desc())
    ).scalars().first()
    assert entry is not None
    assert entry.ip is not None


def test_deactivated_account_cannot_log_in_or_use_existing_session(client, db, monkeypatch):
    _patch_fast_auth(monkeypatch)
    _register_and_login(client, "phase6-deactivate@example.com")

    user = db.execute(select(User).where(User.email == "phase6-deactivate@example.com")).scalar_one()
    AuthService().deactivate_account(db, target_user=user, actor="test-admin")

    # Irreversible via the login route — correct password no longer works.
    login_resp = client.post("/login", json={"email": "phase6-deactivate@example.com", "password": "Password1"})
    assert login_resp.status_code == 401

    # Irreversible via any other route either — the old session was
    # bulk-invalidated as part of deactivation.
    dashboard_resp = client.get("/dashboard/articles")
    assert dashboard_resp.status_code == 401

    db.refresh(user)
    assert user.account_status == AccountStatus.DEACTIVATED
