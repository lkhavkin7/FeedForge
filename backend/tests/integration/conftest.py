"""Shared fixtures for HTTP-level integration tests (Phase 6 DoD and
beyond) — same SAVEPOINT-isolation/dependency-override pattern as
tests/ocl/conftest.py (duplicated rather than shared across a package
import, to keep each test directory independently runnable).
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import Base, get_db

# Phase 11.2 Bug A: Base.metadata is only populated once a model module has
# actually been imported somewhere; _schema itself never imports the
# models, so a test file with no direct model import would otherwise hit
# "relation does not exist" depending on import order from other files.
from app import models  # noqa: F401

settings = get_settings()
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    settings.database_url.rsplit("/", 1)[0] + "/feedforge_test",
)

engine = create_engine(TEST_DATABASE_URL, future=True)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    try:
        conn = engine.connect()
        conn.close()
    except OperationalError as exc:
        pytest.skip(f"Integration tests require a reachable Postgres test DB ({TEST_DATABASE_URL}): {exc}")
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, future=True)

    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def _restart_savepoint(session, trans):
        nonlocal nested
        if not nested.is_active:
            nested = connection.begin_nested()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db):
    """FastAPI TestClient wired to the same SAVEPOINT-isolated session as
    the `db` fixture, via a get_db dependency override."""
    from app.main import app
    from app.security.rate_limit import limiter

    # Phase 11.2 Bug B: slowapi's Limiter is a process-wide singleton keyed
    # by IP, not per-test. /register is capped at 5/minute per IP; without
    # resetting it here, register/login calls accumulate across every test
    # in the session and can 429 unrelated, later tests once the shared
    # per-IP bucket fills up.
    limiter.reset()

    def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app, base_url="http://testserver/api/v1") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
