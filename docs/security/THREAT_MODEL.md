# FeedForge — Threat Model

The current, single threat model for FeedForge. It is a living document: new threats are added as the system grows, numbered in order (TM-01 onward).

Last updated: 2026-12-04 (Phase 17.3, API hardening).

**Provenance.** TM-01 to TM-11 come from the project's original STRIDE analysis, first written as a coursework deliverable (D5) and reconstructed in this repo from the build spec. That file has been folded into this one. TM-12 to TM-18 were added during Phase 17.3.

## 1. Scope and method

**What is covered.** The login/lockout flow and the AI assistant flow (the two sequence diagrams from the original design), plus the API surface as hardened in Phase 17.3. Not yet covered: the Phase 17.5+ components (background worker queue, RAG, MCP server). Add them here when they are built.

**Method.** STRIDE applied per interaction (client to router, router to service, service to database, service to session store), cross-referenced against the misuse cases: MUC-1 credential brute-force, MUC-2 prompt injection, MUC-3 account enumeration, MUC-4 stolen session token reuse. The misuse cases are defined in `docs/FeedForge_UseCase_MisuseCase_Diagram.md`.

**Exposure today.** FeedForge runs on one server reachable only over Tailscale (Phase 17.2). That lowers the likelihood of every external-attacker threat below. The ratings in section 5 are pre-mitigation and do not assume it.

## 2. Catalogue

| ID | STRIDE | Threat | Status |
|---|---|---|---|
| TM-01 | DoS | Volumetric credential stuffing from one IP | ✅ Addressed |
| TM-02 | Info disclosure | Session token readable by script or in transit | ✅ Addressed |
| TM-03 | Tampering / Info disclosure | MITM or TLS downgrade | ✅ Addressed |
| TM-04 | Tampering | Race condition on the failed-attempt counter | ✅ Addressed |
| TM-05 | Tampering / Repudiation | Unsanitized input in audit entries | ✅ Addressed |
| TM-06 | Info disclosure | Login timing side-channel enables enumeration | ✅ Addressed (see also TM-14) |
| TM-07 | DoS | Lockout used as a weapon against a victim | ✅ Addressed |
| TM-08 | Spoofing | Stolen session token replayed | ✅ Addressed |
| TM-09 | Tampering / EoP | Prompt injection through article content | ✅ Addressed (detection, not blocking) |
| TM-10 | DoS | Unlimited calls to the AI assistant routes | ✅ Addressed |
| TM-11 | Info disclosure | Unsanitized search snippets in responses | ✅ Addressed |
| TM-12 | DoS | Request flooding on any endpoint | ✅ Addressed |
| TM-13 | Tampering / DoS | Oversized or unexpected request bodies | ✅ Addressed |
| TM-14 | Info disclosure / DoS | Passwords over bcrypt's 72-byte limit | ✅ Addressed |
| TM-15 | Info disclosure | API keys leaking into the audit log and logs | ⚠ Mostly addressed |
| TM-16 | EoP / Spoofing | A route added later without an auth check | ✅ Addressed |
| TM-17 | DoS (cost) | Any logged-in user can trigger metered refreshes | ⚠ Accepted |
| TM-18 | Info disclosure | Wildcards in the admin user search | ⚠ Accepted |

## 3. Login and lockout flow (TM-01 to TM-08)

### TM-01 — Volumetric credential stuffing (DoS)
**Scenario:** an attacker sprays login attempts across many *different* emails from one IP. Per-account lockout never triggers, because no single account reaches its own 5-attempt threshold, so the auth subsystem absorbs unbounded load.
**Mitigation:** a per-IP rate limiter (`slowapi`) on `/login`, independent of and layered on top of the per-account counter. Current limits are in TM-12.
**Tests:** `tests/integration/test_phase7_hardening.py` (login rate-limited per IP).

### TM-02 — Session token exposure (Information disclosure)
**Scenario:** the session token is readable by client-side JavaScript (for example through an XSS payload elsewhere) or observed in transit, so an attacker gets a valid token without touching the login endpoint.
**Mitigation:** the token is delivered as an `httpOnly` cookie, never exposed to `document.cookie` or `localStorage`, with `SameSite=Strict`, and `Secure` whenever the app runs behind TLS. The token is stored hashed (SHA-256) at rest.

### TM-03 — MITM or TLS downgrade (Tampering / Information disclosure)
**Scenario:** an attacker on the network path forces plain HTTP or intercepts the connection, reading or altering credentials and tokens in flight.
**Mitigation:** TLS 1.2+ only, a `Strict-Transport-Security` header and an HTTP-to-HTTPS redirect at the app layer in a TLS deployment. Since Phase 17.2, Nginx terminates TLS on port 443 and only 443 is published, so plain HTTP is not served at all.

### TM-04 — Non-atomic counter race (Tampering)
**Scenario:** two concurrent login requests for the same account both read `failed_login_attempts` before either writes back, both see a value under the threshold, and both increment. An attacker lands more guesses than the threshold allows by sending them concurrently (a time-of-check/time-of-use bypass).
**Mitigation:** `User.increment_failed_attempts()` is one atomic `UPDATE ... RETURNING` that increments, sets the lockout conditionally and reads the result back in a single round trip. There is never a separate read and write.
**Tests:** `tests/ocl/test_ocl_01_lockout.py`, `test_ocl_b2_lockout_transition.py`.

### TM-05 — Unsanitized audit parameters (Tampering / Repudiation)
**Scenario:** an attacker crafts input (an oversized email or one with control characters) that, logged verbatim, could corrupt the audit trail's structure or later parsing, undermining the record that makes the attack detectable.
**Mitigation:** every `AuditEntry.details` value is capped at 512 characters and stripped of control characters before insert, enforced at the single `log_security_event()` choke point (constraint OCL-10).
**Tests:** `tests/ocl/test_ocl_10_audit_sanitization.py`.

### TM-06 — Timing side-channel enumeration (Information disclosure)
**Scenario:** even with identical response bodies, an attacker measures latency to tell "unknown email" from "known email, locked" from "known email, wrong password", reconstructing which emails are registered (MUC-3).
**Mitigation:** a fixed artificial delay (0.35 s) on every login outcome (unknown, locked, deactivated, wrong password). The real bcrypt check runs concurrently with the delay, not in addition to it, so total time is the longer of the two on every branch.
**Tests:** `tests/ocl/test_muc3_enumeration.py`. See TM-14 for a variant that was found and closed in 17.3.

### TM-07 — Lockout as a weapon (DoS)
**Scenario:** rather than break in, an attacker who knows a victim's email fails their password five times to lock the owner out for the lockout window.
**Mitigation:** the per-IP rate limiter makes this costly to repeat at scale, and the lazy 10-minute auto-unlock bounds how long a single lockout lasts. An admin can also force-unlock.

### TM-08 — Stolen token replay (Spoofing)
**Scenario:** once a token is obtained by any means (TM-02 or otherwise), an attacker replays it to impersonate the victim without needing their password.
**Mitigation:** server-side validation on every request (valid and unexpired), the guarantee that an invalidated token can never validate again, and bulk invalidation of every session on logout, password change or deactivation, so a stolen token dies the moment the owner acts.
**Tests:** `tests/ocl/test_ocl_03_logout_invalidation.py`, `test_ocl_b4_session_validation.py`.

## 4. AI assistant flow (TM-09 to TM-11)

Found by a second STRIDE pass that was added after the first one left the AI assistant unanalyzed. It turned up three real, previously undefended problems.

### TM-09 — Indirect prompt injection through article content (Tampering / EoP)
**Scenario:** article titles and bodies come from five external news APIs FeedForge does not control, yet flow into the same Gemini prompt as the user's own question. The question is checked against an injection block-list, but article text never was. A malicious or compromised news source could embed instructions in an article.
**Mitigation:** the same block-list is applied to article content (`InputSanitizer.article_contains_injection_pattern()`), and a match writes a `SUSPICIOUS_ARTICLE_CONTENT_DETECTED` audit entry. This is deliberately evidence, not a block, because a real news story about AI jailbreaks is plausible legitimate content and blocking it would create false positives. The real structural defense is the fixed, never-reassigned system prompt. This control adds visibility, not a gate.
**Tests:** `tests/unit/test_article_injection_detection.py`, `tests/integration/test_ai_assistant_stride_addendum.py`.

### TM-10 — Unlimited calls to the AI routes (DoS)
**Scenario:** `/assistant/summarize` and `/assistant/ask` had no rate limit. Each call is a real, metered, quota-capped third-party call (Gemini, and SerpAPI for some). An authenticated user could exhaust the free-tier quota for everyone, or run up real cost, from a script.
**Mitigation:** 20 requests per minute per IP on both routes.
**Residual:** this bounds burst abuse only. A slow, sustained drain over a longer window would need a per-user daily quota, which does not exist.
**Tests:** `tests/integration/test_phase7_hardening.py` (assistant routes rate limited per IP).

### TM-11 — Unsanitized search snippets (Information disclosure)
**Scenario:** SerpAPI snippets were appended to the assistant's response verbatim, with no length cap and no control-character stripping, unlike every other external field. React's default escaping stops this being exploitable today, but it depended on frontend behavior.
**Mitigation:** `InputSanitizer.sanitize_search_snippet()` strips control characters and caps each snippet at 300 characters.

## 5. API hardening, Phase 17.3 (TM-12 to TM-18)

### TM-12 — Request flooding on any endpoint (DoS)
**Scenario:** only `/login` and the AI routes had a limit. Any other route could be hit as fast as the client could send.
**Mitigation:** a default limit of 120 per minute per IP on every route, plus tighter per-route limits: register 5/min and 20/hour, login 10/min and 50/hour, refresh 3/min, change-password and change-email 5/hour, admin deactivate and unlock 10/min, audit export 5/hour. Counting uses a moving window, so a burst cannot straddle a window boundary. `/health` is exempt so the Docker healthcheck is never limited.
**How it was found:** the first default-limit test failed. slowapi's middleware silently skipped every route registered through `include_router` on the current FastAPI, so the default limit had never applied to them. It is now a global dependency, and a test pins it.
**Residual:** counters are in memory, so they reset on restart and are not shared between processes. That is fine with one backend process. Revisit if the backend is ever scaled out.
**Tests:** `tests/integration/test_rate_limits.py`.

### TM-13 — Oversized or unexpected request bodies (Tampering / DoS)
**Scenario:** a body with extra fields (for example `"role": "ADMIN"` sent to login or register), or an enormous body.
**Mitigation:** every request model rejects unknown fields (422). String and list fields have length bounds, and admin query parameters are bounded. Nginx caps API request bodies at 64 KB and answers 413 before the app sees them.
**Tests:** `tests/integration/test_input_validation.py`. The Nginx 413 was verified by hand, not by the suite.

### TM-14 — Passwords over bcrypt's 72-byte limit (Information disclosure / DoS)
**Scenario:** bcrypt 5 raises an error for passwords over 72 bytes (bytes, not characters). Before the fix, change-password and change-email returned 500 for such input. Worse, login returned an instant 401 for an existing email but about 0.35 s for an unknown one, which reopened the TM-06 timing leak for long passwords.
**Mitigation:** `sanitize_password` rejects anything over 72 bytes before any user lookup, so login gives the same generic 401 with the same timing. change-password and change-email turn the rejection into their normal 400.
**Tests:** `tests/integration/test_input_validation.py`.

### TM-15 — API keys in the audit log and logs (Information disclosure)
**Scenario:** a failed call to a news provider put the request URL, including the API key, into an exception message that was written to the audit table and the logs.
**Mitigation:** secrets are redacted at the audit choke point (before the 512-character cut), and failed fetches log only the HTTP status or the exception class.
**Residual:** four of the providers take the key in the URL query string, so the key is protected by TLS in transit only and could appear in a provider's own logs. Move them to header auth where the provider supports it.
**Tests:** `tests/unit/test_secret_redaction.py`.

### TM-16 — A route added later without an auth check (EoP / Spoofing)
**Scenario:** a new endpoint ships without `get_current_user`. It would work, pass every existing test and be open to anyone who can reach the server.
**Mitigation:** `test_auth_coverage.py` reads the OpenAPI schema and requires a 401 for an anonymous request on every route outside a short public allowlist (`/health`, register, login, logout), and a 403 on every admin route for a normal user. New routes are protected by default.
**Review result (2026-12-04, all 17 routes):** no user route takes a user id, so nobody can act on another user's account. The session cookie is `httpOnly` and `SameSite=Strict`, which also covers CSRF for the POST and PATCH routes. `/logout` has no guard on purpose.
**Tests:** `tests/integration/test_auth_coverage.py`.

### TM-17 — Cost abuse through manual refresh (DoS, cost)
**Scenario:** any logged-in user can trigger `/dashboard/refresh`, which calls metered third-party APIs.
**Status:** accepted for a single-user app. Limited to 3 per minute per IP. Revisit in Phase 17.5, when refresh moves to a background queue.

### TM-18 — Wildcards in the admin user search (Information disclosure)
**Scenario:** the email filter in `/admin/users` is placed inside an `ILIKE '%...%'`, so `%` and `_` act as wildcards. This is not SQL injection, because the value is a bound parameter.
**Status:** accepted. The route is admin-only and exposes nothing an admin cannot already list.

## 6. Risk ratings (before mitigation)

Ratings for TM-01 to TM-11 are from the original analysis. Ratings for TM-12 to TM-18 are proposed for the 17.3 work.

| ID | Likelihood | Impact | Risk |
|---|---|---|---|
| TM-01 | High | Medium | High |
| TM-02 | Medium | High | High |
| TM-03 | Low | High | Medium |
| TM-04 | Medium | Medium | Medium |
| TM-05 | Low | Medium | Low |
| TM-06 | Medium | Medium | Medium |
| TM-07 | Medium | Medium | Medium |
| TM-08 | Medium | High | High |
| TM-09 | Medium | Medium | Medium |
| TM-10 | High | Medium | High |
| TM-11 | Low | Low | Low |
| TM-12 | Medium | Medium | Medium |
| TM-13 | Medium | Medium | Medium |
| TM-14 | Low | Medium | Low |
| TM-15 | Medium | High | High |
| TM-16 | Low | High | Medium |
| TM-17 | Low | Low | Low |
| TM-18 | Low | Low | Low |

## 7. Residual risk and open items

- **TM-15:** four providers take their API key in the URL. Move to header auth where supported.
- **TM-10 and TM-17:** only per-minute limits exist, no per-user daily quota.
- **Deactivation:** an admin can deactivate any account, including their own. Accepted for a single-user app.
- **Out of scope so far:** device or IP session binding, and a CAPTCHA or IP-reputation service (basic rate limiting was judged enough until there is evidence it is not).
- **Not yet analyzed:** the Phase 17.5+ components (background worker queue, RAG, MCP server). Add them here as they are built.