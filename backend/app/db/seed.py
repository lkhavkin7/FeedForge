"""Default ADMIN seed (Section 6 decision): at least one ADMIN user must
exist for OCL-4 to be testable and for the Phase 6 admin panel to be
reachable. Run once per environment via `python -m app.db.seed` (wired into
docker-compose's backend startup command, after `alembic upgrade head`).

Phase 0 stub: no User model exists yet, so this is a no-op placeholder.
Phase 1 replaces the body with the real idempotent seed (create the ADMIN
from ADMIN_EMAIL/ADMIN_PASSWORD if no user with that email exists yet).
"""
from __future__ import annotations

from app.config import get_settings


def seed_admin() -> None:
    settings = get_settings()
    # Phase 1 TODO: look up app.models.user.User by settings.admin_email;
    # if absent, create with role=ADMIN, status=ACTIVE, using
    # hash_password() (bcrypt cost=settings.bcrypt_cost). Must be
    # idempotent — safe to run on every container start.
    print(f"[seed] Phase 0 stub — no User model yet; would seed {settings.admin_email}")


if __name__ == "__main__":
    seed_admin()
