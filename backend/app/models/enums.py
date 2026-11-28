"""Enums shared across models and services (Section 6/6.1).

All are stored as plain VARCHAR + CHECK constraint (native_enum=False on the
SQLAlchemy side, see individual model columns) rather than native Postgres
ENUM types — extending a native pg enum requires an ALTER TYPE migration,
which conflicts with this project's "purely additive" convention (Section
0.2). A new member here only ever needs a new migration if it's added to a
CHECK constraint; the column itself never changes shape.
"""
from __future__ import annotations

import enum


class AccountStatus(str, enum.Enum):
    """Section 6 decision: extended beyond D2's ACTIVE/LOCKED to include
    DEACTIVATED, per D3's state machine."""

    ACTIVE = "ACTIVE"
    LOCKED = "LOCKED"
    DEACTIVATED = "DEACTIVATED"


class Role(str, enum.Enum):
    USER = "USER"
    ADMIN = "ADMIN"


class DeliveryMethod(str, enum.Enum):
    """Not enumerated explicitly anywhere in D1-D5 or the build spec beyond
    'delivery method' — inferred from the Email Subscriber / Dashboard User
    actor split (Section 4). EMAIL = digest + dashboard; DASHBOARD =
    dashboard-only, no digest. Flagged as a minor unspecified-detail
    decision, not a literal spec value."""

    EMAIL = "EMAIL"
    DASHBOARD = "DASHBOARD"


class Sector(str, enum.Enum):
    """FR-02 / Section 6 — the 7 sectors, listed in the build spec but
    never enumerated elsewhere in D1-D5."""

    TECHNOLOGY = "TECHNOLOGY"
    BUSINESS = "BUSINESS"
    SCIENCE = "SCIENCE"
    POLITICS = "POLITICS"
    HEALTH = "HEALTH"
    SPORTS = "SPORTS"
    WORLD_NEWS = "WORLD_NEWS"


class SecurityEventType(str, enum.Enum):
    """Section 6.1 — the consolidated enum, plus one addition:

    ⚠ DEVIATION: ACCOUNT_CREATED is not in the Section 6.1 list as given,
    but Section 7.0 step 5 explicitly requires writing one AuditLog entry
    on successful registration, and none of the 20 listed event types fit
    a new-account event (SESSION_CREATED is session-issuance, not
    registration — Section 7.0 never issues a session at registration
    time). Added additively, matching the same "found and patched a real
    gap" pattern the build spec's own Logic Review Addendum used in
    rounds 1-4. Flagged here rather than silently added.

    ⚠ DEVIATION: REFRESH_TRIGGERED is a second addition, for the same
    reason. OCL-9 requires manual refresh to write "+1 audit entry
    regardless of outcome" — REFRESH_DENIED already covers the rejected
    case, but there was no paired success-side event, unlike every other
    accept/reject pair in this enum (LOGIN_SUCCESS/LOGIN_FAILURE,
    ACCOUNT_LOCKED/ACCOUNT_UNLOCKED). Section 7.3's router-level audit
    write (Section 5's manual-refresh implementation note) needs exactly
    one of {REFRESH_DENIED, REFRESH_TRIGGERED} per request, decoupled from
    however many ARTICLES_CACHED/API_FETCH_FAILED entries the underlying
    pull itself separately writes.

    ⚠ DEVIATION: LOGIN_BLOCKED_DEACTIVATED is a third addition, found while
    building Phase 6's UC-8 (deactivate account). Section 7.1's login()
    only ever checked for LOCKED; without an explicit DEACTIVATED branch, a
    deactivated user whose password is still correct would fall through to
    the "unlocked" branch and log in successfully — directly breaking UC-8
    and Section 7.5's "irreversible via any user-facing route" requirement.
    Mirrors LOGIN_BLOCKED_LOCKED exactly, including the same constant-delay
    treatment (Section 7.1 step 4) so a fourth branch doesn't reopen TM-06
    by making "deactivated" timing-distinguishable from "locked"/"wrong
    password"/"unknown email".

    ⚠ DEVIATION: SUSPICIOUS_ARTICLE_CONTENT_DETECTED is a fourth addition,
    found while running a STRIDE pass against the AI assistant flow (D5 §5
    had flagged this flow as never having been through one). The existing
    PROMPT_INJECTION_ATTEMPT block-list only ever scanned the user's typed
    query — article title/body, which flows into the same Gemini prompt
    from a far less trusted source (any of 5 external news APIs), was
    never scanned at all. Unlike a query, an article can't simply be
    rejected — the user did nothing wrong, and the block-list keywords
    ("jailbreak", "system prompt") are also plausible legitimate content
    for a news app covering AI-security stories. So this event is
    evidentiary, not blocking: logged, not enforced as a guard.
    """

    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILURE = "LOGIN_FAILURE"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    ACCOUNT_UNLOCKED = "ACCOUNT_UNLOCKED"
    LOGIN_BLOCKED_LOCKED = "LOGIN_BLOCKED_LOCKED"
    LOGOUT = "LOGOUT"
    SESSION_CREATED = "SESSION_CREATED"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    EMAIL_CHANGED = "EMAIL_CHANGED"
    ACCOUNT_DEACTIVATED = "ACCOUNT_DEACTIVATED"
    API_FETCH_FAILED = "API_FETCH_FAILED"
    ARTICLE_REJECTED = "ARTICLE_REJECTED"
    ARTICLES_CACHED = "ARTICLES_CACHED"
    CACHE_PURGED = "CACHE_PURGED"
    DIGEST_DISPATCHED = "DIGEST_DISPATCHED"
    REFRESH_DENIED = "REFRESH_DENIED"
    PROMPT_INJECTION_ATTEMPT = "PROMPT_INJECTION_ATTEMPT"
    AI_SUMMARY_GENERATED = "AI_SUMMARY_GENERATED"
    SERP_SEARCH_TRIGGERED = "SERP_SEARCH_TRIGGERED"
    ACCOUNT_CREATED = "ACCOUNT_CREATED"  # ⚠ addition — see class docstring
    REFRESH_TRIGGERED = "REFRESH_TRIGGERED"  # ⚠ addition — see class docstring
    LOGIN_BLOCKED_DEACTIVATED = "LOGIN_BLOCKED_DEACTIVATED"  # ⚠ addition — see class docstring
    SUSPICIOUS_ARTICLE_CONTENT_DETECTED = "SUSPICIOUS_ARTICLE_CONTENT_DETECTED"  # ⚠ addition — see class docstring
