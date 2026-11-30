"""Centralized settings, loaded from environment variables / .env.

Satisfies NFR-04 (API keys via env vars only) and the Section 9 mock/stub
strategy: every external integration is gated by MOCK_MODE plus its own
per-adapter key, never hardcoded.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Core
    database_url: str = "postgresql+psycopg://feedforge:feedforge@db:5432/feedforge"
    mock_mode: bool = True

    # Whether this instance sits behind a TLS-terminating reverse proxy
    # (nginx/Caddy/ALB) that handles HTTPS for it. Deliberately NOT tied
    # to mock_mode — mock_mode means "using real third-party API keys",
    # not "deployed behind real TLS". This docker-compose stack never
    # terminates TLS itself, so this stays False for every local/dev run
    # regardless of MOCK_MODE, and only becomes True behind a real proxy.
    behind_tls_proxy: bool = False

    # News APIs — redundant sources; a missing key degrades that one
    # source gracefully rather than hard-failing (Section 9).
    newsapi_key: str = ""
    guardian_api_key: str = ""
    nytimes_api_key: str = ""
    gnews_api_key: str = ""
    mediastack_api_key: str = ""

    # AI / search — single-point integrations; missing key hard-fails at
    # startup when mock_mode=False (Section 9).
    gemini_api_key: str = ""
    serpapi_key: str = ""

    # Email — single-point integration, same hard-fail rule.
    sendgrid_api_key: str = ""
    sendgrid_from_address: str = "digest@feedforge.example"

    # Security (NFR-03)
    bcrypt_cost: int = 12
    lockout_threshold: int = 5
    lockout_window_minutes: int = 10
    session_ttl_hours: int = 24

    # Admin seed (Section 6 decision: at least one ADMIN must exist)
    admin_email: str = "admin@feedforge.example"
    admin_password: str = "ChangeMe123!"

    # Phase 10.3: scheduler jobs are pinned to this timezone explicitly,
    # rather than whatever the container clock happens to use.
    scheduler_timezone: str = "UTC"

    # ⚠ DECISION (Phase 4): the frontend origin, for CORS with credentials
    # (cookies) — not addressed anywhere in the spec, which only covers
    # the session cookie's own flags (Section 6), not cross-origin fetch
    # from a separately-served React dev server. Also drives the session
    # cookie's Secure flag: browsers refuse a Secure cookie over plain
    # HTTP, and this whole stack runs over HTTP in local dev (MOCK_MODE),
    # so Secure is only set when mock_mode=False (Section 8's "terminate
    # TLS at a reverse proxy in prod" note implies HTTPS exists by then).
    frontend_origin: str = "http://localhost:5173"

    @model_validator(mode="after")
    def _reject_weak_production_secrets(self) -> "Settings":
        # Production = behind the TLS proxy. Dev and tests leave it false.
        if not self.behind_tls_proxy:
            return self
        pw = self.admin_password
        default = type(self).model_fields["admin_password"].default
        problems = []
        if pw == default:
            problems.append("is the default value")
        if len(pw) < 13:
            problems.append("is shorter than 13 characters")
        if not any(c.isdigit() for c in pw):
            problems.append("has no digit")
        if not any(not c.isalnum() for c in pw):
            problems.append("has no symbol")
        if problems:
            raise ValueError(
                "ADMIN_PASSWORD " + ", ".join(problems)
                + ". Set a strong one in .env before starting."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_api_key(attr_name: str) -> str:
    """Section 5 boundary 2: "Adapters load keys only via load_api_key()".
    A thin, single choke point over Settings — every adapter goes through
    this rather than reading os.environ or a Settings field directly, so
    there's exactly one place that ever touches a raw key value.
    """
    return getattr(get_settings(), attr_name)
