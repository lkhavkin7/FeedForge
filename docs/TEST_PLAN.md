# FeedForge — Test Plan

Covers the automated test suite under `backend/tests/`, as it exists after the Phase 8–11 remediation pass on top of `FEEDFORGE_BUILD_SPEC.md`'s original Phase 0–7 build. This document describes what's actually there — it doesn't propose new test categories beyond what Phase 11 added (`tests/regression/`) and what Phase 8-10 required (a handful of new unit tests alongside existing code fixes).

## 1. Strategy Overview

Three test categories, all under `backend/tests/`, all run with `pytest`:

| Category | Directory | What it covers | Isolation |
|---|---|---|---|
| **Unit** | `tests/unit/` | Pure logic with no HTTP layer and, where possible, no DB: prompt-string consistency, scheduler config, adapter behavior, health check. | None needed — no shared state. |
| **OCL / integration (constraint-level)** | `tests/ocl/` | Each of the 14 formal OCL/OCL-B constraints from the build spec, one test file per constraint, plus the MUC-3 enumeration suite. Real HTTP requests via FastAPI `TestClient` against a real Postgres test DB. | SAVEPOINT-based: each test gets a nested transaction that's rolled back at teardown, even though application code calls `db.commit()` internally. |
| **Integration (feature-level)** | `tests/integration/` | Cross-cutting HTTP-level behavior that isn't a single formal constraint: Phase 6 admin/account routes, Phase 7 hardening (headers, rate limiting). Same TestClient + real Postgres pattern as `tests/ocl/`. | Same SAVEPOINT pattern (duplicated `conftest.py`, deliberately — see §3). |
| **Regression** | `tests/regression/` | Stubs pinning five critical user-facing flows end-to-end, so a future change that breaks one of them fails a named, isolatable suite rather than only showing up as a diff in `tests/ocl`. | Reuses `tests/ocl/conftest.py`'s fixtures (imported, not copied — see §3). Run in isolation via `pytest -m regression`. |

**Tools:** `pytest` + `pytest-asyncio` (`asyncio_mode = "auto"` in `pyproject.toml`, so `async def test_...` needs no decorator), FastAPI's `TestClient` (httpx-based), and a real PostgreSQL database — `feedforge_test`, created the same way `backend/db_init/001_create_test_db.sql` creates it inside the Docker Compose `db` service. No test in this suite mocks the database; `MOCK_MODE=true` only affects the five news adapters, Gemini, SerpAPI, and SendGrid (see §4), never Postgres.

**How to run:**
```
cd backend
export TEST_DATABASE_URL=postgresql+psycopg://feedforge:feedforge@<host>:<port>/feedforge_test
pytest tests/ocl tests/integration tests/unit tests/regression   # everything
pytest -m regression                                             # regression suite only
```
If `TEST_DATABASE_URL` isn't set, `tests/ocl/conftest.py` and `tests/integration/conftest.py` both fall back to `<DATABASE_URL's host/port>/feedforge_test`, and both skip (not fail) with a clear message if that database isn't reachable — see each file's `_schema` fixture.

**Note on MOCK_MODE:** the suite is designed to run against mocked external integrations (Gemini/SerpAPI/SendGrid/news APIs) regardless of the live app's current `.env` value — real calls in an automated suite are flaky, rate-limited, and not free. Override explicitly rather than editing `.env`:
```
docker compose exec -e MOCK_MODE=true backend pytest -v
```

## 2. Unit Test Inventory

| Test file | Covers | Maps to |
|---|---|---|
| `tests/unit/test_health.py` | `/health` returns 200 + `{"status": "ok"}` | Baseline smoke test, no FR/OCL mapping. |
| `tests/unit/test_ai_assistant_prompt.py` | `AIAssistant.SYSTEM_PROMPT` contains `GeminiClient.INSUFFICIENT_ANSWER_MARKER` verbatim | Phase 8.2 fix (FR-08's live-mode SerpAPI fallback trigger) — guards against the mock and live insufficiency markers drifting apart again. |
| `tests/unit/test_scheduler_timezone.py` | `create_scheduler().get_jobs()` are all pinned to `settings.scheduler_timezone` | Phase 10.3 fix. |
| `tests/unit/test_mediastack_politics_skip.py` | `MediastackAdapter.fetch_articles(POLITICS)` returns `[]`; other sectors still return fixture articles | Phase 10.4 fix. |
| `tests/unit/test_article_injection_detection.py` | `InputSanitizer.article_contains_injection_pattern()` correctly flags/ignores article content | STRIDE addendum TM-09 (D5 §6) |

## 3. OCL / Integration Constraint Inventory

One row per constraint, reusing the build spec's own §10 table (not reinvented here) plus the two suites added in Phase 11.2:

| ID | Context | Rule | Test file |
|---|---|---|---|
| OCL-1 | `User` | `failedLoginAttempts >= 5` ⇒ `LOCKED` + `lockoutExpiry` set | `tests/ocl/test_ocl_01_lockout.py` |
| OCL-2 | `User` | `passwordHash` non-null, ≥60 chars, starts `$2b$` | `tests/ocl/test_ocl_02_hash_format.py` |
| OCL-3 | `UserAccount::logout()` | post: all sessions for that account `isValid=false` | `tests/ocl/test_ocl_03_logout_invalidation.py` |
| OCL-4 | `AuditLog::getEntries()` | pre: caller.role == ADMIN | `tests/ocl/test_ocl_04_audit_rbac.py` |
| OCL-5 | `AIAssistant::summarize()` | pre: input sanitized, ≤maxInputLength, no injection pattern | `tests/ocl/test_ocl_05_ai_input_gate.py` |
| OCL-6 | `ArticleCache` | `cacheDate != today` ⇒ `articles` empty | `tests/ocl/test_ocl_06_cache_purge.py` |
| OCL-7 | `ArticleCache::addArticles()` | pre: every article passed `validateArticle()` | `tests/ocl/test_ocl_07_cache_write_gate.py` |
| OCL-8 | `EmailDigestService::dispatchDigests()` | pre: cache fresh & non-empty; post: exactly +1 audit entry | `tests/ocl/test_ocl_08_digest_gate.py` |
| OCL-9 | `IngestionPipeline::manualRefresh()` | pre: valid session; post: +1 audit entry regardless of outcome | `tests/ocl/test_ocl_09_manual_refresh_gate.py` |
| OCL-10 | `AuditLog::logSecurityEvent()` | pre: `details` ≤512 chars, no control chars | `tests/ocl/test_ocl_10_audit_sanitization.py` |
| OCL-B1 | `AuthService::login()` | pre/post: successful login contract | `tests/ocl/test_ocl_b1_login_contract.py` |
| OCL-B2 | `AuthService::login()` (5th failure) | post: lockout transition contract | `tests/ocl/test_ocl_b2_lockout_transition.py` |
| OCL-B3 | `AIAssistant::summarize()` | pre/post: AI assistant contract, `systemPrompt` unchanged | `tests/ocl/test_ocl_b3_ai_contract.py` |
| OCL-B4 | `AuthService::validateSession()` | post: session validation contract | `tests/ocl/test_ocl_b4_session_validation.py` |
| MUC-3 | `AuthService.register/login`, `routers/account.py::change_email` | Identical response (status + body) for existing-vs-new email, unknown-vs-wrong-password, taken-vs-free target email | `tests/ocl/test_muc3_enumeration.py` (Phase 11.2) |

**Feature-level integration tests** (not tied to a single OCL ID):

| Test file | Covers |
|---|---|
| `tests/integration/test_phase6_account_admin.py` | Admin RBAC (403 for non-admin, 200 for admin), password-change session invalidation/reissue, deactivation irreversibility, the Phase 10.1 `/admin/users` lookup endpoint, and the Phase 10.2 audit-IP fix for password/email change. |
| `tests/integration/test_phase7_hardening.py` | Security headers present on every response; HSTS absent under `MOCK_MODE=true`; `/login` rate-limited per IP. |
| `tests/integration/test_ai_assistant_stride_addendum.py` | Suspicious article content logs `SUSPICIOUS_ARTICLE_CONTENT_DETECTED` without blocking the response; clean articles don't. |

## 4. Mock Design

| Integration | What's mocked | Why | Exercised by | What changes when `MOCK_MODE=false` |
|---|---|---|---|---|
| NewsAPI, Guardian, NYTimes, GNews, Mediastack | `fetch_articles()` returns `fixtures/<source>_sample.json` instead of a live HTTP call | 5 redundant sources; a missing/absent key degrades gracefully to fixture data rather than failing | `tests/ocl/test_ocl_09_manual_refresh_gate.py` (refresh pulls fixture data end-to-end), `tests/regression/test_regression_refresh_and_digest.py`, `tests/unit/test_mediastack_politics_skip.py` | Each adapter's `_fetch_live()` runs instead; still ungated by anything in `MOCK_MODE=false` alone — a missing per-adapter key still falls back to fixture data even then (§9 of the build spec). |
| Gemini | `GeminiClient._mock_summarize()`/`_mock_answer()` return a naive extractive summary / a canned answer keyed on keyword overlap | Single-point integration; free-tier/no-key demo must still work | `tests/ocl/test_ocl_05_ai_input_gate.py`, `test_ocl_b3_ai_contract.py`, `tests/regression/test_regression_ai_assistant.py` | `_live_generate()` calls the real Gemini API; requires `GEMINI_API_KEY` or startup hard-fails (Phase 8.2 fixed the live prompt to target the same insufficiency marker the mock uses). |
| SerpAPI | `SerpAPIClient` mock path returns 2-3 canned snippets | Single-point integration, same free-tier rationale | Indirectly via `AIAssistant.summarize()`'s web-search-fallback branch (`test_ocl_b3_ai_contract.py`'s `test_in_article_question_contract`, which takes the no-fallback path; the fallback-triggered path isn't separately asserted beyond the mock's own canned-answer heuristic) | Real SerpAPI HTTP call; requires `SERPAPI_KEY`. |
| SendGrid | `SendGridClient._write_to_outbox()` writes the rendered HTML to `outbox/` instead of sending | Single-point integration; digest generation must be fully testable without a real account | `tests/ocl/test_ocl_08_digest_gate.py`, `tests/regression/test_regression_refresh_and_digest.py` (both assert an `.html` file lands in a monkeypatched `OUTBOX_DIR`) | `_send_live()` calls the real SendGrid v3 Mail Send API; requires `SENDGRID_API_KEY` (Phase 8.1 fixed a syntax error in this exact code path). |

All four mock paths run through the same validation/sanitization code as the real ones — mocking only replaces the network call, never the security logic around it (this is asserted implicitly: `InputSanitizer.validate_article()` and `AIAssistant`'s injection gate run unconditionally regardless of `MOCK_MODE`).

## 5. Regression Suite

Added in Phase 11.3, under `tests/regression/`, marked with `@pytest.mark.regression` (registered in `pyproject.toml`'s `[tool.pytest.ini_options]`). Each file pins one critical end-to-end flow and is meant to be *extended*, not replaced, if that flow's behavior changes:

| File | Flow pinned |
|---|---|
| `test_regression_login_flow.py` | register → login → use an authenticated route → logout → confirm 401 after. |
| `test_regression_lockout_then_unlock.py` | 5 failed logins → `LOCKED` → still rejected while `lockout_expiry` is in the future → lazy-unlocks and succeeds once it's elapsed. |
| `test_regression_refresh_and_digest.py` | Manual refresh caches articles without dispatching a digest; `EmailDigestService.dispatch_digests()` sends to sector-matched `EMAIL` subscribers and writes exactly one audit entry. |
| `test_regression_ai_assistant.py` | Summarize + ask (legitimate question) both succeed; a prompt-injection payload is rejected with 400. |
| `test_regression_admin_actions.py` | Admin deactivate locks the target out of login; admin force-unlock resets lockout state. |

`tests/regression/conftest.py` imports `client`/`db`/`_schema` from `tests/ocl/conftest.py` rather than duplicating them a third time — see that file's docstring. This matters concretely: those fixtures carry the two fixes from Phase 11.2 Step 1 (the `Base.metadata` model-import fix and the per-test `limiter.reset()`), and a fresh copy without them would silently reintroduce both bugs for this directory alone.

Run in isolation: `pytest -m regression`. Run as part of everything: included in `pytest tests/ocl tests/integration tests/unit tests/regression`.

## 6. AI-Assistance Note

This test suite — and this document — was authored with Claude Code assistance, consistent with how the rest of the FeedForge build was produced (see the base build spec's own conventions). AI-authored tests were reviewed against each OCL constraint's or misuse case's actual stated pre/post-condition before being accepted, not taken as-is: in particular, the two latent fixture bugs described in Phase 11.2 (an import-order dependency in `Base.metadata` population, and a process-wide rate limiter never resetting between tests) were caught by actually running the new MUC-3 tests against a real Postgres instance and observing real, reproducible failures — not by inspection.

## 7. Known Gaps

- **MUC-2 (prompt injection) has been through a formal STRIDE pass** as of D5 §6, which found and closed three real gaps (TM-09 indirect injection via article content, TM-10 missing rate limiting, TM-11 unsanitized search snippets) — see `tests/unit/test_article_injection_detection.py`, `tests/integration/test_ai_assistant_stride_addendum.py`, and `test_phase7_hardening.py::test_assistant_routes_are_rate_limited_per_ip` for the corresponding coverage. `docs/PENTEST_PLAN.md`'s "AI assistant boundary" section remains the active-testing complement to this design-time pass, not a replacement for it. One acknowledged residual gap from TM-10: the rate limiter bounds burst-rate abuse only, not sustained low-and-slow quota exhaustion over a longer window — per-user daily quotas would close that but don't exist yet.
- **The regression suite is a set of stubs, not exhaustive end-to-end coverage.** It pins five flows chosen for being the highest-value/most-likely-to-regress; it does not cover every UC/MUC combination the OCL suite already covers structurally.
- **No CI workflow exists yet** (no `.github/workflows/`), so none of this runs automatically on push — see Phase 8.1's note on the same gap for the Python-3.11-import-check specifically. Running the suite is currently a manual/pre-release step.
- **SerpAPI's web-search-fallback branch has no dedicated assertion of the fallback firing** (only the no-fallback branch and the mock's own canned-answer heuristic are directly asserted) — see §4's SerpAPI row.