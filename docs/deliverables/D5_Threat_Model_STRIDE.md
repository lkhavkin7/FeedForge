# FeedForge — Deliverable 5: Threat Model — STRIDE Analysis of the Login/Lockout Flow

*Reconstructed for repo traceability from `FEEDFORGE_BUILD_SPEC.md` §8 and §11. The resolution/status column is taken directly from the build spec; the threat descriptions, STRIDE categories, and risk ratings are reconstructed to be consistent with it.*

## 1. Scope

This threat model is run against both sequence diagrams from Deliverable 3: **Sequence Diagram 1 (Login & Lockout)** in §3 below, and **Sequence Diagram 2 (AI Assistant)** in the §6 addendum, added after an initial pass left the AI assistant flow unanalyzed — see §5, Residual Risk, for what's still open.

## 2. Methodology

STRIDE applied per interaction in the sequence diagram (client→router, router→service, service→database, service→session store), cross-referenced against the misuse cases from Deliverable 1 (primarily MUC-1 Credential Brute-Force, MUC-3 Account Enumeration, MUC-4 Stolen Session Token Reuse).

## 3. Threat Catalogue

| ID | STRIDE Category | Threat | Status |
|---|---|---|---|
| TM-01 | Denial of Service | Volumetric credential-stuffing load from a single IP across many accounts | ✅ Addressed |
| TM-02 | Information Disclosure | Session token exposed to a script or intercepted in transit | ✅ Addressed |
| TM-03 | Tampering / Information Disclosure | Man-in-the-middle interception or TLS downgrade | ✅ Addressed |
| TM-04 | Tampering | Non-atomic failed-attempt counter allows a race-condition bypass of lockout | ✅ Addressed |
| TM-05 | Tampering / Repudiation | Unsanitized parameters injected into audit log entries | ✅ Addressed |
| TM-06 | Information Disclosure | Timing side-channel distinguishes login outcomes, enabling enumeration | ✅ Addressed |
| TM-07 | Denial of Service | Attacker weaponizes the lockout mechanism itself against a known victim account | ✅ Addressed |
| TM-08 | Spoofing | Stolen session token replayed to impersonate the victim | ✅ Addressed |

### TM-01 — Volumetric Credential Stuffing (Denial of Service)
**Scenario:** an attacker sprays login attempts across many *different* target emails from one IP address. Per-account lockout doesn't stop this — no single account ever reaches its own 5-attempt threshold, so the attack proceeds unthrottled at the account layer, and the auth subsystem absorbs unbounded load.
**Mitigation:** a per-IP token-bucket rate limiter (`slowapi`) in front of `/login`, independent of and layered on top of the per-account counter.

### TM-02 — Session Token Exposure (Information Disclosure)
**Scenario:** the session token is readable by client-side JavaScript (e.g., via an XSS payload elsewhere in the app) or observable in transit, letting an attacker capture a valid token without ever touching the login endpoint.
**Mitigation:** the token is delivered as an `httpOnly` cookie — never exposed to `document.cookie` or `localStorage` — and `Secure` in any non-mock deployment, forcing TLS-only transit.

### TM-03 — MITM / TLS Downgrade (Tampering / Information Disclosure)
**Scenario:** an attacker positioned on the network path forces the connection to plain HTTP or intercepts it, reading or altering credentials and tokens in flight.
**Mitigation:** TLS 1.2+ enforced, `Strict-Transport-Security` header issued, and an HTTP→HTTPS redirect at the app layer in any non-mock deployment.

### TM-04 — Non-Atomic Counter Race (Tampering)
**Scenario:** two concurrent login requests against the same account both read `failedLoginAttempts` before either writes back, both see a value below the lockout threshold, and both increment independently — letting an attacker land more effective guesses than the threshold should allow via concurrency (a TOCTOU bypass).
**Mitigation:** `incrementFailedAttempts()` is a single atomic `UPDATE ... RETURNING` — increment, conditional lockout-set, and read-back happen in one round trip, never a separate read-then-write.

### TM-05 — Unsanitized Audit Parameters (Tampering / Repudiation)
**Scenario:** an attacker crafts input (e.g., an oversized or control-character-laden attempted email) that, if logged verbatim, could corrupt the audit trail's structure or later parsing — undermining the very record that's supposed to make the attack forensically detectable.
**Mitigation:** OCL-10 — every `AuditEntry.details` value is length-capped at 512 characters and stripped of control characters before insert, enforced at the single `logSecurityEvent()` choke point.

### TM-06 — Timing Side-Channel Enumeration (Information Disclosure)
**Scenario:** even with an identical HTTP response body across outcomes, an attacker measures response latency to distinguish "unknown email" from "known email, locked" from "known email, wrong password" — reconstructing which emails are registered purely from timing, feeding MUC-3.
**Mitigation:** a fixed artificial delay applied to *all three* (now four, with `DEACTIVATED`) outcomes, and the real bcrypt verification runs concurrently with — not in addition to — that delay, so total wall time is `max(bcrypt_time, delay)` on every branch alike.

### TM-07 — Lockout-as-Weapon (Denial of Service)
**Scenario:** rather than trying to break in, an attacker who merely knows a victim's email deliberately fails their password 5 times to force `ACCOUNT_LOCKED` — denying the legitimate owner access to their own account for the lockout window.
**Mitigation:** the same per-IP rate limiter as TM-01 makes this costly to repeat at scale; the lazy 10-minute auto-unlock also bounds how long any single successful lockout attack can last.

### TM-08 — Stolen Token Replay (Spoofing)
**Scenario:** once a token is obtained by any means (TM-02 or otherwise), an attacker replays it against protected routes to fully impersonate the victim without ever needing their password.
**Mitigation:** server-side validation on every request (`SessionToken.isValid`/`isExpired`), OCL-B4's guarantee that an invalidated token can never re-validate, and the bulk-invalidation pattern (`UserAccount.logout()`) that a password change or admin deactivation can trigger to immediately kill a stolen token's usefulness.

## 4. Risk Summary (Pre-Mitigation)

| ID | Likelihood | Impact | Pre-Mitigation Risk |
|---|---|---|---|
| TM-01 | High | Medium | High |
| TM-02 | Medium | High | High |
| TM-03 | Low | High | Medium |
| TM-04 | Medium | Medium | Medium |
| TM-05 | Low | Medium | Low |
| TM-06 | Medium | Medium | Medium |
| TM-07 | Medium | Medium | Medium |
| TM-08 | Medium | High | High |

All eight are rated ✅ Addressed post-mitigation per §3; no threat in this catalogue currently carries open residual risk.

## 5. Residual Risk & Future Work

**This threat model initially covered only the login/lockout sequence diagram.** The AI assistant flow was added in the §6 addendum below, closing that gap — it found three real, previously-undefended issues (TM-09/10/11), not just a formality. One new residual item from that pass: TM-10's rate limiter bounds burst-rate abuse only, not sustained low-and-slow quota exhaustion over a longer window; per-user daily quotas would close that but don't exist yet.

Other explicitly out-of-scope items at this stage: real third-party credential handling, device/IP session binding, and a full CAPTCHA/IP-reputation integration (basic IP rate limiting was judged sufficient for the current threat level; a CAPTCHA is deferred until there's evidence the rate limiter alone isn't holding).

## 6. Addendum — AI Assistant Flow (Sequence Diagram 2)

Run against **Sequence Diagram 2 (AI Assistant)** from Deliverable 3, cross-referenced against MUC-2 (Prompt Injection) — the flow §1/§5 originally flagged as never having been through STRIDE. Same per-interaction methodology as §2/§3 above.

| ID | STRIDE Category | Threat | Status |
|---|---|---|---|
| TM-09 | Tampering / Elevation of Privilege | Indirect prompt injection via article content — an untrusted source, unlike the user's own query — reaching the same Gemini prompt unfiltered | ✅ Addressed (detection, not blocking) |
| TM-10 | Denial of Service | No rate limiting on `/assistant/summarize` or `/assistant/ask`, unlike `/login` — unbounded metered third-party API calls per authenticated user | ✅ Addressed |
| TM-11 | Information Disclosure | Unsanitized third-party SerpAPI snippets reaching the response body | ✅ Addressed |

### TM-09 — Indirect Prompt Injection via Article Content (Tampering / Elevation of Privilege)
**Scenario:** article title/body — sourced from 5 external news APIs FeedForge doesn't control — flows into the exact same Gemini prompt as the user's own query (`prompt = systemPrompt + article + sanitizedQuery`, D3 Sequence Diagram 2), but was never scanned against the injection block-list the way the query is. A malicious or compromised news source could embed instructions directly in an article's title or body.
**Mitigation:** `InputSanitizer.article_contains_injection_pattern()` applies the same block-list regex to article content and logs a new `SUSPICIOUS_ARTICLE_CONTENT_DETECTED` audit entry when it matches — deliberately evidentiary rather than blocking, since a real news article about AI jailbreaks or system-prompt leaks is entirely plausible legitimate content, not necessarily an attack; rejecting it outright would create false positives against exactly the kind of AI-security coverage a news app should be able to summarize. The fixed, never-reassigned `SYSTEM_PROMPT` (OCL-B3) remains the structural defense against the article actually hijacking the model's behavior; this addition adds visibility, not a gate.

### TM-10 — Unrate-Limited AI Assistant Endpoints (Denial of Service)
**Scenario:** `/assistant/summarize` and `/assistant/ask` had no rate limiting at all, unlike `/login`'s 5–10/minute limiters. Every call triggers a real, metered, quota-capped third-party API call (Gemini, and conditionally SerpAPI). MUC-2's own threat actor (Malicious User) already holds valid credentials by definition, so this required no additional access to exploit — a scripted loop from one authenticated account could exhaust free-tier quota or run up real cost within minutes, denying the feature to every other user.
**Mitigation:** `@limiter.limit("20/minute")` added to both routes, same per-IP `slowapi` mechanism as `/login`. This bounds burst-rate abuse consistent with the app's existing rate-limiting paradigm; it doesn't cap sustained low-and-slow abuse over a longer window, which would need per-user daily quotas — flagged as residual/future work in §5 above, matching how `/login`'s own rate limiter doesn't claim to solve every DoS variant either.

### TM-11 — Unsanitized Third-Party Search Snippets (Information Disclosure)
**Scenario:** SerpAPI search-result snippets were appended to the AI assistant's response verbatim — no length cap, no control-character stripping — unlike every other external-facing field in the codebase (NFR-05's stated principle). The React frontend's default JSX escaping means this isn't a working XSS today, but it's a real inconsistency, and depends on frontend behavior this defense-in-depth layer no longer has to trust blindly.
**Mitigation:** `InputSanitizer.sanitize_search_snippet()` strips control characters and caps each snippet at 300 characters before it reaches `_augment_with_search()`.

**Risk Summary (Pre-Mitigation):**

| ID | Likelihood | Impact | Pre-Mitigation Risk |
|---|---|---|---|
| TM-09 | Medium | Medium | Medium |
| TM-10 | High | Medium | High |
| TM-11 | Low | Low | Low |

All three are rated ✅ Addressed post-mitigation. Test coverage: `tests/unit/test_article_injection_detection.py` (TM-09 detector logic), `tests/integration/test_ai_assistant_stride_addendum.py` (TM-09 end-to-end audit behavior), `tests/integration/test_phase7_hardening.py::test_assistant_routes_are_rate_limited_per_ip` (TM-10).

*See the project's Penetration Testing Plan §3.9 for the active-testing complement to this addendum.*