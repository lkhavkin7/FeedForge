"""OCL-2: User — passwordHash non-null, >=60 chars, starts $2b$."""
from __future__ import annotations

from app.models.user import User


def test_hash_password_format():
    h = User.hash_password("Password1", cost=4)
    assert h is not None
    assert len(h) >= 60
    assert h.startswith("$2b$")


def test_verify_password_roundtrip():
    h = User.hash_password("Password1", cost=4)
    user = User(email="ocl2@example.com", password_hash=h, role="USER", account_status="ACTIVE")
    assert user.verify_password("Password1") is True
    assert user.verify_password("WrongPassword1") is False
