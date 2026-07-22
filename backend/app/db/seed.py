"""Default ADMIN seed (Section 6 decision): at least one ADMIN user must
exist for OCL-4 to be testable and for the Phase 6 admin panel to be
reachable. Run via `python -m app.db.seed`, wired into docker-compose's
backend startup command after `alembic upgrade head`. Idempotent — safe to
run on every container start.
"""
from __future__ import annotations

import logging

from app.config import get_settings
from app.db.session import SessionLocal
from app.logging_config import configure_logging
from app.models.account import UserAccount
from app.models.enums import AccountStatus, Role
from app.models.subscription import SubscriptionPreference
from app.models.user import User

logger = logging.getLogger(__name__)


def seed_admin() -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        existing = User.get_by_email(db, settings.admin_email.strip().lower())
        if existing is not None:
            logger.info("admin already exists: %s", settings.admin_email)
            return
        admin = User(
            email=settings.admin_email.strip().lower(),
            password_hash=User.hash_password(settings.admin_password, cost=settings.bcrypt_cost),
            role=Role.ADMIN.value,
            account_status=AccountStatus.ACTIVE.value,
        )
        db.add(admin)
        db.flush()
        db.add(UserAccount(user_id=admin.id))
        db.add(SubscriptionPreference(user_id=admin.id, sectors=[]))
        db.commit()
        logger.info("created admin: %s", settings.admin_email)
    finally:
        db.close()


if __name__ == "__main__":
    configure_logging()
    seed_admin()
