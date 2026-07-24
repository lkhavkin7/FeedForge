# FeedForge — Deliverable 5: Threat Model — STRIDE Analysis of the Login/Lockout Flow

*Reconstructed for repo traceability from `FEEDFORGE_BUILD_SPEC.md` §8 and §11. The resolution/status column is taken directly from the build spec; the threat descriptions, STRIDE categories, and risk ratings are reconstructed to be consistent with it.*

## 1. Scope

This threat model is run against **Sequence Diagram 1 (Login & Lockout)** from Deliverable 3 only. It is explicitly *not* a threat model of the whole system — the AI assistant flow (Sequence Diagram 2) has never been through a STRIDE pass; see §5, Residual Risk.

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

**This threat model's scope is deliberately narrow.** STRIDE has only ever been run against the login/lockout sequence diagram. **The AI assistant flow (MUC-2, prompt injection) has never been through a STRIDE pass at all** — its defenses (input sanitization, injection pattern blocking, hashed logging) were built directly from the misuse case in Deliverable 1, not validated against a systematic threat enumeration the way the login flow was. This is real, acknowledged future work — a "Deliverable 6" candidate — not something to silently backfill into this document after the fact.

Other explicitly out-of-scope items at this stage: real third-party credential handling, device/IP session binding, and a full CAPTCHA/IP-reputation integration (basic IP rate limiting was judged sufficient for the current threat level; a CAPTCHA is deferred until there's evidence the rate limiter alone isn't holding).

*See the project's Penetration Testing Plan for the active-testing follow-through on this gap — its "AI assistant boundary" test category is the first real look at MUC-2 from a STRIDE-equivalent angle.*