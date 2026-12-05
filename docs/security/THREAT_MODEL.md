# FeedForge — Threat Model (living document)

Current threat model. TM-01 to TM-11 were analyzed in the original STRIDE pass and are
kept in `docs/deliverables/D5_Threat_Model_STRIDE.md` (full scenarios and mitigations);
they are summarized here so this file is the single current list. New threats are added
here, numbered from TM-12.

Last updated: 2026-12-04 (Phase 17.3, API hardening).

## 1. Catalogue

| ID | STRIDE | Threat | Status | Detail |
|---|---|---|---|---|
| TM-01 | DoS | Volumetric credential stuffing from one IP | ✅ Addressed | D5 |
| TM-02 | Info disclosure | Session token readable by script or in transit | ✅ Addressed | D5 |
| TM-03 | Tampering / Info disclosure | MITM or TLS downgrade | ✅ Addressed | D5 |
| TM-04 | Tampering | Race condition on the failed-attempt counter | ✅ Addressed | D5 |
| TM-05 | Tampering / Repudiation | Unsanitized input in audit entries | ✅ Addressed | D5 |
| TM-06 | Info disclosure | Login timing side-channel enables enumeration | ✅ Addressed (see TM-14) | D5 |
| TM-07 | DoS | Lockout used as a weapon against a victim | ✅ Addressed | D5 |
| TM-08 | Spoofing | Stolen session token replayed | ✅ Addressed | D5 |
| TM-09 | Tampering / EoP | Prompt injection via article content | ✅ Addressed (detection) | D5 §6 |
| TM-10 | DoS | Unlimited calls to the AI assistant routes | ✅ Addressed | D5 §6 |
| TM-11 | Info disclosure | Unsanitized search snippets in responses | ✅ Addressed | D5 §6 |
| TM-12 | DoS | Request flooding on any endpoint | ✅ Addressed | §2 |
| TM-13 | Tampering / DoS | Oversized or unexpected request bodies | ✅ Addressed | §2 |
| TM-14 | Info disclosure / DoS | Passwords over bcrypt's 72-byte limit | ✅ Addressed | §2 |
| TM-15 | Info disclosure | API keys leaking into the audit log and logs | ⚠ Mostly addressed | §2 |
| TM-16 | EoP / Spoofing | A route added later without an auth check | ✅ Addressed | §2 |
| TM-17 | DoS (cost) | Any logged-in user can trigger metered refreshes | ⚠ Accepted | §2 |
| TM-18 | Info disclosure | Wildcards in the admin user search | ⚠ Accepted | §2 |

## 2. Phase 17.3 additions

### TM-12 — Request flooding on any endpoint (DoS)
**Scenario:** only /login and the AI routes had a limit. Any other route could be hit as fast as the client could send.
**Mitigation:** a default limit of 120/minute per IP on every route, plus tighter per-route limits (register 5/min and 20/hour, login 10/min and 50/hour, refresh 3/min, change-password and change-email 5/hour, admin actions 10/min, audit export 5/hour). Moving-window counting, so a burst can't straddle a window boundary. /health is exempt so the Docker healthcheck is never limited.
**How it was found:** the first default-limit test failed. slowapi's middleware silently skipped every route registered through `include_router` on the current FastAPI, so the default limit had never applied. It is now a global dependency, and a test pins it.
**Residual:** counters are in memory, so they reset on restart and aren't shared between processes. Fine with one backend process. Revisit if the backend is ever scaled out.

### TM-13 — Oversized or unexpected request bodies (Tampering / DoS)
**Scenario:** a body with extra fields (e.g. `"role": "ADMIN"` sent to login or register) or an enormous body.
**Mitigation:** every request model rejects unknown fields (422). String and list fields have length bounds, and admin query parameters are bounded. Nginx caps API bodies at 64 KB and answers 413 before the app sees them.

### TM-14 — Passwords over bcrypt's 72-byte limit (Info disclosure / DoS)
**Scenario:** bcrypt 5 raises an error for passwords over 72 bytes (bytes, not characters). Before the fix, change-password and change-email returned 500 for such input. Worse, login returned an instant 401 for an existing email but about 0.35 s for an unknown one, which reopened the TM-06 timing leak for long passwords.
**Mitigation:** `sanitize_password` rejects anything over 72 bytes before any user lookup, so login gives the same generic 401 with the same timing. change-password and change-email map the rejection to their normal 400.

### TM-15 — API keys in the audit log and logs (Information disclosure)
**Scenario:** a failed call to a news provider put the request URL, including the API key, into an exception message that was written to the audit table and the logs.
**Mitigation:** secrets are redacted at the audit choke point (before the 512-character cut), and failed fetches log only the HTTP status or the exception class.
**Residual:** four of the providers take the key in the URL query string, so the key is protected by TLS in transit only and could appear in a provider's own logs. Move providers to header auth where they support it.

### TM-16 — A route added later without an auth check (EoP / Spoofing)
**Scenario:** a new endpoint ships without `get_current_user`. It would work, pass every existing test and be open to anyone who can reach the server.
**Mitigation:** `test_auth_coverage.py` reads the OpenAPI schema and requires a 401 for an anonymous request on every route outside a short PUBLIC allowlist (/health, register, login, logout), and a 403 on every admin route for a normal user. New routes are protected by default.
**Review result (2026-12-04, all 17 routes):** no user route takes a user id, so there is no way to act on another user's account. The session cookie is httpOnly and SameSite=Strict, which also covers CSRF. /logout has no guard on purpose.

### TM-17 — Cost abuse through manual refresh (DoS, cost)
**Scenario:** any logged-in user can trigger /dashboard/refresh, which calls metered third-party APIs.
**Status:** accepted for a single-user app. Limited to 3/minute per IP. Revisit in 17.5 when refresh moves to a background queue.

### TM-18 — Wildcards in the admin user search (Information disclosure)
**Scenario:** the email filter in /admin/users is placed inside an `ILIKE '%...%'`, so `%` and `_` act as wildcards. Not SQL injection (the value is a bound parameter).
**Status:** accepted. Admin-only, and it exposes nothing an admin can't already list.

## 3. Residual risk and open items
- TM-15: provider keys in URLs (see above).
- TM-10 / TM-17: no per-user daily quota, only per-minute limits.
- Deactivation: an admin can deactivate any account, including their own. Accepted for a single-user app.
- Not yet analyzed: the Phase 17.5+ components (worker queue, RAG, MCP server). Add them here as they are built.