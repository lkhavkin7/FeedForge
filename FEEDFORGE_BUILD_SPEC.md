# FeedForge — Master Build Specification

**For: Claude Code. Read this entire document before writing any code.**

This is the single source of truth for implementing FeedForge. It
consolidates five graded academic deliverables (D1–D5, a UML/OCL security
modeling project) into an actionable engineering spec. Where the academic
model is silent or inconsistent, this doc makes an explicit decision and
flags it `⚠ DECISION` — follow the stated default unless the user says
otherwise.

## 0. How to Use This Document

1. Build in the phase order given in **Section 14**. Each phase has a Definition
   of Done — don't start the next phase until the current one's DoD is met
   (or explicitly deferred to the Future Work backlog).
2. **Never remove or rename** a class, method, or attribute that traces back
   to D2/D3/D4's class diagrams — the project's own convention across
   deliverables is *purely additive* change. If you need to deviate, flag it,
   don't silently do it.
3. Every new endpoint, service method, or DB write path should have a
   docstring/comment citing which FR/NFR/OCL/UC it satisfies, e.g.
   `# Satisfies OCL-1, NFR-03, MUC-1`. This traceability is a first-class
   requirement of the project, not decoration.
4. **No real API keys exist yet.** Every external integration (5 news APIs,
   Gemini, SerpAPI, SendGrid) must run in a mock/stub mode by default (see
   Section 9) and be a one-env-var swap away from real credentials.
5. Target: a **full production-ready app**. If time runs short, stop at the
   end of whichever phase you reach — everything after that point becomes
   "Future Work" for the final presentation, not a failure. Say clearly in
   your final summary which phases shipped and which didn't.
6. Full deliverable text (D1–D5) and the supplementary
   `FeedForge_UseCase_MisuseCase_Diagram.md` are the underlying source
   material this spec was built from — treat this spec as authoritative for
   implementation, but consult those if something here seems ambiguous.

---

## 1. Project Mission

FeedForge is a daily news-digest SaaS platform. It pulls articles from five
news APIs once a day at 11am, filters by user-selected sector, and delivers
them via email digest or an interactive dashboard. A built-in AI assistant
summarizes articles and answers follow-up questions, falling back to live
web search when the article alone doesn't answer the question. Core design
principle: **no article content is ever persisted** — everything is fetched
fresh daily and purged at midnight (GDPR data-minimization by design).

## 2. Tech Stack (locked, per C-01/C-02 — do not substitute)

| Layer | Choice |
|---|---|
| Backend | Python 3.11+, FastAPI |
| Frontend | React |
| Database | PostgreSQL — **user accounts & subscription preferences only** |
| Scheduler | APScheduler (11am ingestion job) |
| Auth | Custom (bcrypt + opaque server-side session tokens — **not** JWT, see §6) |
| News sources | NewsAPI, The Guardian API, NYTimes API, GNews, Mediastack |
| AI | Gemini 1.5 Flash |
| Search fallback | SerpAPI |
| Email | SendGrid |
| Containerization | Docker + docker-compose (backend, frontend, Postgres) |

---

## 3. Requirements Registry

### Functional
| ID | Requirement |
|---|---|
| FR-01 | Register + authenticate via secure login flow |
| FR-02 | Subscribe to one or more of 7 sectors |
| FR-03 | Auto-pull from 5 APIs daily at 11am, normalize to unified schema |
| FR-04 | Email digest delivered within 30 min of the pull |
| FR-05 | Dashboard: today's articles, filterable by sector + keyword |
| FR-06 | Manual "refresh now" trigger |
| FR-07 | AI chat widget summarizes a selected article |
| FR-08 | AI assistant can trigger SerpAPI search when article alone is insufficient |
| FR-09 | **Discard all article data at end of each calendar day** |
| FR-10 | Manage account preferences (sectors, delivery method, email) |

### Non-Functional
| ID | Requirement | OWASP |
|---|---|---|
| NFR-01 | Full pull + dispatch within 30 min | — |
| NFR-02 | Ingestion pipeline extensible without core changes | — |
| NFR-03 | bcrypt (cost≥12); lockout after 5 fails/10 min; sessions invalidated on logout | A07 |
| NFR-04 | API keys via env vars only; TLS 1.2+ in transit | A02 |
| NFR-05 | All input sanitized/parameterized; AI never gets raw input | A03 |

### Constraints
C-01 (stack, above) · C-02 (free-tier services only) · C-03 (no article persistence past the day; GDPR Art. 5(1)(e); only email + password hash persisted).

---

## 4. Actors, Use Cases, Misuse Cases

Full detail in `FeedForge_UseCase_MisuseCase_Diagram.md`. Summary:

**Actors:** New User, Registered User (→ Email Subscriber, Dashboard User, Admin), Scheduler (system actor), External Attacker, Malicious User (is-a Registered User).

**Use cases to implement:** UC-1 Register & Subscribe · UC-2 Receive Daily Digest · UC-3 Search Dashboard & AI Summary · UC-4 Log In · UC-5 Manual Refresh · UC-6 Manage Preferences · UC-7 Admin Review Audit Log · UC-8 Admin Deactivate Account.

**Misuse cases the system must actively defend against:** MUC-1 Credential Brute-Force · MUC-2 Prompt Injection · MUC-3 Account Enumeration · MUC-4 Stolen Session Token Reuse.

⚠ **DECISION**: UC-4 (Log In) and UC-1 (Register) are the two highest-value flows — build them first (Phase 1), before ingestion or AI.

---

## 5. Architecture

Layered, four tiers (per D4):

```
Presentation Tier      → React dashboard (+ rendered SendGrid digest)
Application/API Tier   → single FastAPI service: AuthService, IngestionPipeline,
                          InputSanitizer, AIAssistant, EmailDigestService, AuditLog
                          Driven by: APScheduler (11am job) + user REST calls
Data Tier              → PostgreSQL (User, UserAccount, SessionToken,
                          SubscriptionPreference) + in-memory ArticleCache
External Service Tier   → 5 news adapters, Gemini client, SerpAPI client,
                          SendGrid client — all behind adapter interfaces
```

**Four security boundaries** (map directly to router/middleware layers):

| # | Boundary | Enforcement |
|---|---|---|
| 1 | Client ↔ Application | `AuthService.validate_session()` on every route except `/register`, `/login` |
| 2 | Application ↔ External Service | Adapters load keys only via `load_api_key()`; all outbound text passes `InputSanitizer`; TLS everywhere |
| 3 | Application ↔ Data | `ArticleCache` writes gated by `validate_article()`; Postgres writes parameterized |
| 4 | Application ↔ AuditLog | Append-only; every component may write, only `ADMIN` may read |

---

## 6. Domain Model → Implementation

⚠ **DECISION**: `SessionToken` is an **opaque, cryptographically-random,
server-side-validated token** (e.g. `secrets.token_urlsafe(32)`), stored in
a `sessions` table and looked up on every request — **not a JWT**. This
matches D2's `tokenValue`/`isValid` design (a stateless JWT can't be
"invalidated" server-side, which OCL-3/OCL-B4 require).

⚠ **DECISION**: Deliver the session token to the browser as an `httpOnly`,
`Secure`, `SameSite=Strict` cookie — not `localStorage`/`Authorization`
header. This directly implements a D5 residual-risk recommendation
(client-side hardening against token theft, TM-02/TM-08) at zero added cost.

⚠ **DECISION**: `AccountStatus` = `{ACTIVE, LOCKED, DEACTIVATED}`. D2's
diagram only shows `ACTIVE`/`LOCKED`; D3's state machine requires
`DEACTIVATED` too. Extend additively (consistent with the project's own
"purely additive" convention).

⚠ **DECISION**: Skip a full "PendingVerification" email-confirmation loop —
it's in D3's state machine but was never an FR in D1. Register sets a new
user straight to `ACTIVE`. Leave email verification as a Future Work item
(§15) rather than building an unrequested feature.

⚠ **DECISION**: `token_value` is hashed at rest using a **fast deterministic
hash (SHA-256), never bcrypt**. Session validation happens on *every*
protected request, so it must stay cheap — bcrypt's deliberate ~100–300ms
cost is correct for passwords (checked once, at login) but would make the
whole app unusably slow if reused here.

⚠ **DECISION**: At least one `ADMIN` user must exist for OCL-4 to be
testable at all and for the Phase 6 admin panel to be reachable. Add a
seed step (Alembic seed migration or a `create_admin` CLI command run once
in Phase 0/1) that creates a default admin from env vars
(`ADMIN_EMAIL`/`ADMIN_PASSWORD`) in non-prod environments.

⚠ **DECISION**: `AuditLog.get_entries()` ships in **two stages**. Phase 1
builds a minimal `get_entries(limit, offset)` — enough to make OCL-4's RBAC
gate genuinely unit-testable the moment `AuditLog` exists, without waiting
on anything from later phases. Phase 6 extends the *same* method
additively with the full `AuditFilter` (date range, event type, actor) for
the real admin UI. Don't build the rich filter twice — Phase 6 adds a
parameter, it doesn't replace the method.

| Class (from D2/D4) | Postgres table? | Key fields | Key methods |
|---|---|---|---|
| `User` | ✅ | id, email, password_hash, failed_login_attempts, account_status, lockout_expiry, role (`USER`/`ADMIN`) | `hash_password`, `verify_password`, `increment_failed_attempts` (atomic!) |
| `UserAccount` | ✅ | account_id, user_id, created_at, last_login, delivery_method | `logout()`, `update_preference()` |
| `SessionToken` | ✅ | token_id, user_id, token_value (SHA-256 hash at rest), issued_at, expires_at, is_valid | `invalidate()`, `is_expired()` |
| `SubscriptionPreference` | ✅ | preference_id, user_id, sectors (array/enum set), delivery_method | `get_sectors()`, `update_sectors()` |
| `Article` | ❌ in-memory only | article_id, title, body, source_api, sector, published_at | `get_summary()` |
| `ArticleCache` | ❌ in-memory only | articles: dict[Sector, list[Article]], cache_date, last_refreshed | `add_articles()`, `purge()`, `is_stale()` |
| `AuditEntry` | ✅ (append-only) | id, type, details, actor, ip, timestamp | — |

⚠ **DECISION**: `actor` stores `user_id` (stable, survives an email change)
whenever a `User` row exists for the event. It falls back to the raw
attempted-email string **only** for unknown-account login attempts, where
there's no `User` row to reference at all. Without this distinction, an
admin later changing their own email would make every prior audit entry
that stored the old email un-attributable to the current account — storing
`user_id` for known users avoids that entirely. `actor` is a free-text
column, not a foreign key, precisely because it must hold either shape.

**`Sector` enum** (FR-02, never enumerated elsewhere in this spec):
`TECHNOLOGY, BUSINESS, SCIENCE, POLITICS, HEALTH, SPORTS, WORLD_NEWS`

**Services (stateless, no DB table):** `AuthService`, `IngestionPipeline`,
`InputSanitizer`, `AIAssistant`, `EmailDigestService`, `AuditLog`.

**Adapters (External Service Tier):** `NewsAPIClient` (abstract) →
`NewsAPIAdapter`, `GuardianAdapter`, `NYTimesAdapter`, `GNewsAdapter`,
`MediastackAdapter`; plus `GeminiClient`, `SerpAPIClient`, `SendGridClient`.

### 6.1 `SecurityEventType` — Consolidated Enum

Referenced piecemeal across D2–D5; the full literal set Claude Code should
implement in one place:

```
LOGIN_SUCCESS, LOGIN_FAILURE, ACCOUNT_LOCKED, ACCOUNT_UNLOCKED,
LOGIN_BLOCKED_LOCKED, LOGOUT, SESSION_CREATED, SESSION_EXPIRED,
PASSWORD_CHANGED, EMAIL_CHANGED, ACCOUNT_DEACTIVATED, API_FETCH_FAILED,
ARTICLE_REJECTED, ARTICLES_CACHED, CACHE_PURGED, DIGEST_DISPATCHED,
REFRESH_DENIED, PROMPT_INJECTION_ATTEMPT, AI_SUMMARY_GENERATED,
SERP_SEARCH_TRIGGERED
```

---

## 7. Behavioral Flows

### 7.0 Registration & Duplicate-Email Defense (D1 UC-1, MUC-3)
1. `sanitize_input(email, password)`
2. Enforce password-strength rule (not formally specified elsewhere —
   ⚠ **DECISION**: min 8 chars + at least one digit, since D1 never gave a
   concrete rule beyond "enforces password strength requirements")
3. Check for an existing account with that email
4. **Regardless of whether the email already exists**, return the exact same
   generic response ("if an account can be created with this email, check
   your inbox") with the same HTTP status and comparable timing — never a
   distinguishable "email already registered" error. This is UC-1's own
   alternate flow and MUC-3's registration-side defense; it's easy to build
   correctly and easy to accidentally regress later by adding a "friendlier"
   duplicate-email message, so call this out in code review.
5. On success: `hash_password()` (bcrypt cost 12), create `User` +
   `UserAccount` + `SubscriptionPreference`, status `ACTIVE`, write one
   `AuditLog` entry

### 7.1 Login & Lockout (D3 Sequence Diagram 1)
1. `sanitize_input(email, password)`
2. `lookup_by_email(email)`
3. **Lazy unlock (check this before anything else):** if a record exists,
   `account_status == LOCKED`, and `lockout_expiry <= now()`, flip it back to
   `ACTIVE` and reset `failed_login_attempts = 0` before continuing — the
   10-minute window is enforced by checking the timestamp at the *next*
   login attempt, not by a background/scheduled job. There is no separate
   "auto-unlock" process to build.

   ⚠ **Do not** write an `ACCOUNT_UNLOCKED` audit entry here, even though it
   seems natural to. OCL-B1/B2 both require `login()` to increase the audit
   log by **exactly +1** — if this same request also logs the lazy-unlock
   transition, a login that happens to follow an expired lockout produces
   +2 and silently breaks an already-graded formal constraint. The unlock
   moment is still reconstructable from `lockout_expiry` plus the absence
   of further `LOGIN_BLOCKED_LOCKED` entries after it. `ACCOUNT_UNLOCKED`'s
   real home is the admin force-unlock action in §7.5, which isn't a
   `login()` call and isn't bound by that postcondition.
4. **Branch into exactly one of three cases below.** Apply the same
   constant artificial delay (`await asyncio.sleep(FIXED_AUTH_DELAY)`) in
   all three before responding, so response time never reveals which one
   fired — this is a deliberate correction from an earlier draft that only
   delayed the unknown-email case, which left locked-vs-not-locked
   distinguishable by timing:
   - **No record found:** apply the delay, return the generic 401, log
     `LOGIN_FAILURE`. No `User` row exists to touch.
   - **Record found, still locked** (after step 3's lazy-unlock check still
     shows `LOCKED` with `lockout_expiry > now()`): apply the delay, return
     the generic 401, log `LOGIN_BLOCKED_LOCKED`. **Do not** call
     `increment_failed_attempts()` again and do not touch the counter —
     the original diagram never re-increments an already-locked account,
     it only short-circuits.
   - **Record found, unlocked:** apply the delay while running the real
     `verify_password()` (bcrypt is appropriate here — this path is only
     reachable a handful of times before lockout, so it doesn't carry the
     CPU-exhaustion risk the locked branch would).
     - Wrong password → `increment_failed_attempts()` as a **single atomic
       UPDATE ... RETURNING** (e.g. `SET failed_login_attempts =
       failed_login_attempts + 1, account_status = CASE WHEN
       failed_login_attempts + 1 >= 5 THEN 'LOCKED' ELSE account_status END,
       lockout_expiry = CASE WHEN failed_login_attempts + 1 >= 5 THEN
       now() + interval '10 minutes' ELSE lockout_expiry END ... RETURNING
       failed_login_attempts, account_status`) — increment, conditional
       lockout-set, and reading back the result all happen in one
       round-trip, never a separate read-then-write, which is what actually
       closes D5's TM-04 race condition. Branch the audit event on the
       **returned** value: `LOCKED` → log `ACCOUNT_LOCKED`; otherwise log
       `LOGIN_FAILURE`. Either way, return the generic 401.
     - Correct password → reset `failed_login_attempts = 0`, issue a
       `SessionToken` (`expiresAt = now + 24h`, per D3's diagram), log
       `LOGIN_SUCCESS`, return 200.
5. Every branch above writes **exactly one** `AuditLog` entry via
   `log_security_event()` — never zero, never more than one per attempt —
   whose `details` param has passed **OCL-10** sanitization first.

### 7.2 AI Assistant / Prompt Injection Defense (D3 Sequence Diagram 2)
1. `validate_session(token)` required before any `/summarize` or `/ask` call
2. `InputSanitizer.validate(query)`: size check + regex block on
   `(?i).*(ignore|override|system prompt|jailbreak).*`
3. Rejected input → 400, logged as `PROMPT_INJECTION_ATTEMPT` (**hash the
   query before logging it — never store the raw attempted payload**, per
   the D3 diagram's own annotation)
4. Approved input → build prompt as `systemPrompt (fixed) + article + sanitizedQuery`,
   call Gemini
5. If the answer isn't in the article, `needs_web_search()` → SerpAPI with the
   sanitized query, API key loaded from env, never exposed

### 7.3 Ingestion, Validation & Digest Dispatch (D4 Activity Diagram)
1. Trigger: APScheduler 11am **or** authenticated manual refresh
   (`validate_session()` required — OCL-9)

   ⚠ **Implementation note:** OCL-9's "+1 audit entry regardless of
   outcome" guarantee cannot live entirely inside `manualRefresh()` — D4's
   own prose requires the audit write even for a `REFRESH_DENIED` rejection
   that happens *before* `manualRefresh()` is ever called. Put the audit
   write in the **router/endpoint handler** that wraps the session check,
   not only inside the service method. Also: the router receives an opaque
   session-cookie string, resolves it to a `SessionToken` row via
   `validate_session()`, and only *then* passes the resolved token object
   into `manualRefresh(requesterToken)` — don't pass the raw cookie string
   into the service layer.
2. Fork: 5 adapters call `fetch_articles(sector)` concurrently over TLS
3. Per-source failure → `log_failure()`, continue with remaining sources
   (never fail the whole pull for one dead API)
4. `normalize(raw)` → `Article`
5. `validate_article()` → reject malformed (logged, discarded) → `sanitize_article()`
6. `ArticleCache.add_articles()` — only path that writes the cache (OCL-7)
7. Scheduled runs only: `dispatch_digests()` (requires non-empty fresh cache,
   OCL-8) → `format_digest()` → `send_email()` per EMAIL subscriber → **one**
   `DIGEST_DISPATCHED` audit entry with subscriber count

   ⚠ **Phase-sequencing note:** this is the final step of the **same**
   11am APScheduler job as steps 1–6, not a separate timer chained after
   it. Phase 2 builds the job through step 6; Phase 3 doesn't add a second
   scheduled job, it extends the existing one with this step. Build the
   Phase 2 job as a single function that already has a (no-op until Phase 3)
   call site for dispatch at the end, so Phase 3 is additive, not a refactor.

### 7.4 User Account State Machine (D3)
`Active ⇄ Locked` (5 fails / 10-min lazy auto-unlock, per §7.1 step 3) ·
`Active → LoggedIn` (successful login, issues `SessionToken`) ·
`LoggedIn → SessionExpired` (token expiry) · `LoggedIn → Active` (logout,
invalidates token) · `* → Deactivated` (ADMIN only, irreversible by the user).

### 7.5 Admin & Preference Operations (UC-6, UC-7, UC-8)
Never given a flow in D2–D5 beyond the RBAC gate itself — spelled out here
so Phase 6 has something concrete to build against:
- **UC-6 Manage Preferences:** `update_sectors()` / `update_preference()` —
  session-validated, ordinary owner-only write (no elevated role needed).
  ⚠ **DECISION**: also add "change password" and "change email" actions
  here — both are explicitly part of FR-10's text ("manage account
  preferences: sectors, delivery method, **email**"), but neither had a
  flow written anywhere before now:
  - **Change password:** re-verify the current password with
    `verify_password()` (no anti-enumeration/constant-delay concerns here —
    this is an authenticated action behind a valid session, not the public
    login endpoint), `hash_password()` the new one (same strength rule as
    §7.0). Reuse the **same bulk-invalidate mechanism `logout()`/UC-8
    deactivate already use** — invalidate every `SessionToken` for that
    `user_id`, including the current one — then issue a fresh token the
    same way `login()`'s success path does, so the user isn't forced to
    re-enter credentials mid-flow. No new session-management method is
    needed; this is the existing "invalidate all" pattern plus the
    existing "issue a token" pattern, run back to back. Log
    `PASSWORD_CHANGED` — this is a distinct method from `login()`, so it
    isn't bound by OCL-B1/B2's "+1 exactly" postcondition.
  - **Change email:** re-verify current password, update `User.email`,
    apply the same duplicate-check/generic-response discipline as §7.0
    (don't leak whether another account already holds the target email).
    Log `EMAIL_CHANGED`. Because `AuditEntry.actor` for known users now
    stores `user_id` rather than the email itself (see §6's updated note),
    changing the email doesn't retroactively corrupt older audit rows.
- **UC-7 Review Audit Log (Admin):** `GET /admin/audit-log`, gated by
  OCL-4. Accept an `AuditFilter` query object (date range, `event_type`,
  actor) — referenced in D2's `getEntries(filter: AuditFilter)` signature
  but never given a schema anywhere; define it as a simple Pydantic model
  with all fields optional.
- **UC-8 Deactivate Account (Admin):** sets `DEACTIVATED`, invalidates every
  `SessionToken` for that user, logs `ACCOUNT_DEACTIVATED`. Irreversible via
  any user-facing route (matches the D3 state machine's note that this
  transition cannot be undone by the user).
- **Bonus (Admin): Force-Unlock Account.** Not tied to any UC/OCL, but cheap
  and expected in production — lets an admin flip `LOCKED` → `ACTIVE` and
  reset `failed_login_attempts` before the 10-minute window elapses. This
  is the **only** place `ACCOUNT_UNLOCKED` is actually emitted — see the
  §7.1 step 3 note on why the lazy-unlock path deliberately does not log it.

### 7.6 Midnight Purge (FR-09, C-03 — never described in D2–D5 beyond "purge()" existing as a method name)
1. A **second, independent** APScheduler job — not related to the 11am
   ingestion job — runs daily at 00:00 and calls `ArticleCache.purge()`.
2. Every in-memory article across every sector is discarded; `cache_date`
   and `last_refreshed` are cleared.
3. No session or RBAC gate applies — this job is system-triggered, not
   user-triggered, so there's nothing here analogous to OCL-9's
   session-validation gate on manual refresh.
4. Logs one `CACHE_PURGED` audit entry. This is the only place in the whole
   system whose *purpose* is to serve as evidence: C-03's "no article
   persistence past the day" is a GDPR data-minimization commitment
   (Art. 5(1)(e)), and this entry is what lets anyone later confirm the
   purge actually ran on schedule, not just that the code exists.

---

## 8. Security Controls Checklist

| Control | Implementation |
|---|---|
| Password storage | bcrypt cost=12; min 8 chars + 1 digit before hashing (§7.0) |
| Lockout | 5 fails/10 min, atomic counter, lazy unlock at next login attempt (§7.1) |
| Anti-enumeration | Identical generic responses, login + registration |
| Anti-timing-attack | Constant artificial delay across all three login outcomes — unknown email, wrong password, locked account (§7.1); never a real/dummy bcrypt call on the locked path |
| Session lifecycle | httpOnly/Secure/SameSite cookie, server-side invalidation, never re-validated once invalid |
| Transport | TLS 1.2+ (terminate at load balancer/reverse proxy in prod; enforce via `Strict-Transport-Security` header + redirect in the app) |
| Secrets | Env vars only, `load_api_key()` pattern, throws if absent |
| Input handling | `InputSanitizer` before every DB write and every external API call |
| AI hardening | Fixed system prompt, length cap, injection regex block-list |
| RBAC | `ADMIN`-only: audit log reads, account deactivation |
| Audit log | Append-only (no UPDATE/DELETE anywhere in the codebase touches it), sanitized params (OCL-10) |
| Data minimization | `ArticleCache` never touches Postgres; independent midnight APScheduler job purges it and logs `CACHE_PURGED` (§7.6) |
| Rate limiting | ⚠ **DECISION**: add a basic **in-process, in-memory** IP-based token-bucket limiter (e.g. `slowapi`) in front of `/login` and `/register`, independent of the per-account counter — directly closes D5's TM-01/TM-07 finding (lockout-as-DoS-weapon) without adding a new infra dependency outside C-01's locked stack. A Redis-backed limiter is *only* needed once the app runs on more than one instance — that's Future Work, not now. |
| CSP | Add `Content-Security-Policy` middleware in FastAPI (defense noted in D5, cheap to add now) |

---

## 9. Mock/Stub Strategy (no real API keys yet)

Every external integration must work **out of the box with zero real
credentials**, and become "real" via a single env var change:

```
MOCK_MODE=true   # default — all adapters return fixture data
MOCK_MODE=false  # requires real keys present, or startup fails loudly
```

- **News adapters (×5):** each has a `fixtures/<source>_sample.json` with
  ~10 realistic articles per sector. `fetch_articles()` returns fixture data
  when `MOCK_MODE=true`, **or** — even with `MOCK_MODE=false` — when that
  one adapter's own key env var is unset (log a startup warning, don't
  hard-fail). These 5 sources are redundant by design, so a missing key
  degrades gracefully to that source alone, mirroring D4's own "proceed
  with remaining sources" behavior for a failed API call.
- **GeminiClient, SerpAPIClient, SendGridClient:** no redundant fallback
  exists for these. Under `MOCK_MODE=false`, a missing key for any of the
  three should hard-fail at startup rather than silently mock — that's the
  "or startup fails loudly" behavior described above.
- **GeminiClient:** mock mode returns a canned but *content-aware* summary
  (e.g., naive extractive summary — first + last sentence of the article
  body) so the demo doesn't look fake, plus a fixed set of canned answers
  for the "follow-up question" flow.
- **SerpAPIClient:** mock mode returns 2–3 canned "search result" snippets.
- **SendGridClient:** mock mode logs the fully-rendered digest HTML to a
  local `outbox/` directory instead of sending, so digest generation is
  fully testable without a real account.
- All four mock paths still run through the **same** validation/sanitization
  code paths as the real ones — mocking only replaces the network call, never
  the security logic around it.

---

## 10. OCL Constraint Registry (enforce in code + test 1:1)

All violations raise `SecurityConstraintException` and write an `AuditLog`
entry (`AuditLog.log_security_event()`, sanitized per OCL-10). Implement as
a small `security/guards.py` module with an `enforce(condition, message,
event_type)` helper used at every constraint site — one central pattern, not
copy-pasted checks.

| ID | Context | Rule | Test file |
|---|---|---|---|
| OCL-1 | `User` | `failedLoginAttempts >= 5` ⇒ `LOCKED` + `lockoutExpiry` set | `tests/ocl/test_ocl_01_lockout.py` |
| OCL-2 | `User` | `passwordHash` non-null, ≥60 chars, starts `$2b$` | `tests/ocl/test_ocl_02_hash_format.py` |
| OCL-3 | `UserAccount::logout()` | post: all sessions for that account `isValid=false` | `tests/ocl/test_ocl_03_logout_invalidation.py` |
| OCL-4 | `AuditLog::getEntries()` | pre: caller.role == ADMIN | `tests/ocl/test_ocl_04_audit_rbac.py`¹ |
| OCL-5 | `AIAssistant::summarize()` | pre: input sanitized, ≤maxInputLength, no injection pattern | `tests/ocl/test_ocl_05_ai_input_gate.py` |
| OCL-6 | `ArticleCache` | `cacheDate != today` ⇒ `articles` empty | `tests/ocl/test_ocl_06_cache_purge.py`² |
| OCL-7 | `ArticleCache::addArticles()` | pre: every article passed `validateArticle()` | `tests/ocl/test_ocl_07_cache_write_gate.py` |
| OCL-8 | `EmailDigestService::dispatchDigests()` | pre: cache fresh & non-empty; post: exactly +1 audit entry with subscriber count | `tests/ocl/test_ocl_08_digest_gate.py` |
| OCL-9 | `IngestionPipeline::manualRefresh()` | pre: `validateSession()` true; post: +1 audit entry regardless of outcome | `tests/ocl/test_ocl_09_manual_refresh_gate.py`³ |
| OCL-10 | `AuditLog::logSecurityEvent()` | pre: `details` sanitized, ≤512 chars, no control chars | `tests/ocl/test_ocl_10_audit_sanitization.py` |
| OCL-B1 | `AuthService::login()` | pre: account ACTIVE & <5 fails & password verifies; post: valid non-expired token, `failedLoginAttempts` reset, +1 audit entry | `tests/ocl/test_ocl_b1_login_contract.py` |
| OCL-B2 | `AuthService::login()` (5th failure) | post: `LOCKED`, future `lockoutExpiry`, `failedLoginAttempts=5`, no token issued, +1 audit entry | `tests/ocl/test_ocl_b2_lockout_transition.py` |
| OCL-B3 | `AIAssistant::summarize()` | pre: valid session + sanitized input; post: non-empty result, +1 audit entry, `systemPrompt` unchanged | `tests/ocl/test_ocl_b3_ai_contract.py` |
| OCL-B4 | `AuthService::validateSession()` | post: true only if valid & unexpired; rejections always audited; invalidated tokens never revalidate | `tests/ocl/test_ocl_b4_session_validation.py` |

Every test above should be a **real integration test against a test DB**
(not a mock), asserting the pre/post condition literally — this is what
"pytest suite mapped 1:1 to each constraint" means in practice.

¹ Testable from Phase 1 onward against the minimal
`get_entries(current_user=admin, limit, offset)` signature built then (see
§6's decision on staged `get_entries()`) — the HTTP route (`/admin/audit-log`)
and the richer `AuditFilter` parameter both wait for Phase 6, but OCL-4's
RBAC gate itself doesn't need either to be tested.

² D2's literal invariant (`cacheDate = today() implies articles->notEmpty()`)
is unsatisfiable during the pre-11am window each day, or on a day every
adapter fails — it's over-strict as written. Only implement the safe
half (`cacheDate != today ⇒ empty`, i.e. the purge guarantee); don't try to
force the cache non-empty just because the date rolled over.

³ The "+1 audit entry regardless of outcome" postcondition must be enforced
at the router layer wrapping `manualRefresh()`, not solely inside the
method — see §7.3's implementation note. Practically, this means the OCL-9
test must exercise the actual HTTP route (FastAPI `TestClient`) rather than
calling the service method directly — calling `manualRefresh()` in
isolation can't observe a router-level audit write on a rejected,
invalid-session request. This also means the test can't be written before
Phase 4, since that's when the route exists — it's already scoped there in
§14, not Phase 1.

---

## 11. Threat Model Carryover (D5) & Backlog

D5 found 8 STRIDE threats (TM-01..08) against the login/lockout flow. Status:

| Threat | This spec's resolution |
|---|---|
| TM-01, TM-07 (no IP-independent throttle) | ✅ addressed — basic IP rate limiter (§8) |
| TM-02, TM-08 (token theft/replay) | ✅ addressed — httpOnly/Secure cookies (§6), OCL-B4 |
| TM-03 (MITM/downgrade) | ✅ addressed — TLS/HSTS (§8) |
| TM-04 (non-atomic counter race) | ✅ addressed — atomic UPDATE (§7.1) |
| TM-05 (unsanitized audit params) | ✅ addressed — OCL-10 |
| TM-06 (timing side-channel) | ✅ addressed — constant-delay equalization across all three login outcomes, not just unknown-email (§7.1) |

**Known gap, explicitly deferred:** D5 only ever ran STRIDE against the
login/lockout diagram. **MUC-2 (prompt injection) has never been
STRIDE-analyzed.** This is real future work — a "Deliverable 6" candidate —
not something to silently backfill here. Call it out by name in the final
presentation as planned future work, per the user's direction.

---

## 12. Repository Layout

```
feedforge/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py                # env vars, MOCK_MODE
│   │   ├── models/                  # user.py, session.py, subscription.py, audit.py
│   │   ├── schemas/                 # Pydantic request/response models
│   │   ├── services/                # auth_service.py, ingestion_pipeline.py,
│   │   │                            # input_sanitizer.py, ai_assistant.py,
│   │   │                            # email_digest_service.py, audit_log.py
│   │   ├── adapters/                # news/*.py (5), gemini_client.py,
│   │   │                            # serpapi_client.py, sendgrid_client.py
│   │   ├── routers/                 # auth.py, dashboard.py, assistant.py,
│   │   │                            # account.py, admin.py
│   │   ├── security/                # guards.py (OCL enforcement), rate_limit.py
│   │   ├── jobs/                    # scheduler.py (APScheduler 11am job)
│   │   └── db/                      # session/engine, Alembic migrations
│   ├── fixtures/                    # mock adapter response data
│   ├── tests/
│   │   ├── ocl/                     # one file per OCL/OCL-B constraint
│   │   ├── unit/
│   │   └── integration/
│   ├── alembic/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   ├── package.json
│   └── Dockerfile
├── docs/
│   ├── deliverables/                # D1-D5 originals, for traceability
│   └── FeedForge_UseCase_MisuseCase_Diagram.md
├── docker-compose.yml
├── .env.example
└── FEEDFORGE_BUILD_SPEC.md          # this file
```

---

## 13. Environment Template (`.env.example`)

```
# Core
DATABASE_URL=postgresql://feedforge:feedforge@db:5432/feedforge
SECRET_KEY=change-me
MOCK_MODE=true

# News APIs (leave blank while MOCK_MODE=true)
NEWSAPI_KEY=
GUARDIAN_API_KEY=
NYTIMES_API_KEY=
GNEWS_API_KEY=
MEDIASTACK_API_KEY=

# AI
GEMINI_API_KEY=
SERPAPI_KEY=

# Email
SENDGRID_API_KEY=
SENDGRID_FROM_ADDRESS=digest@feedforge.example

# Security
BCRYPT_COST=12
LOCKOUT_THRESHOLD=5
LOCKOUT_WINDOW_MINUTES=10
SESSION_TTL_HOURS=24
```

---

## 14. Build Phases

| Phase | Scope | Satisfies | DoD |
|---|---|---|---|
| **0** | Repo scaffold, Docker Compose (FastAPI+Postgres+React), Alembic, `.env.example` | C-01 | `docker-compose up` boots all 3 services |
| **1** | Security spine: `User`, `UserAccount`, `SessionToken`, `AuthService`, `AuditLog`, `InputSanitizer` — register/login/logout/lockout | UC-1, UC-4, NFR-03, MUC-1, MUC-3, MUC-4, OCL-1/2/3/4/10, OCL-B1/B2/B4, TM-04/05/06 closure | All Phase-1 OCL tests pass (OCL-4 at the service-layer, per footnote 1); manual curl-through of registration duplicate-email + full lockout flow works; default ADMIN seeded |
| **2** | Ingestion: 5 mock adapters, `IngestionPipeline`, `ArticleCache`, 11am APScheduler job (with a call-site stub for Phase 3's dispatch step), **separate midnight APScheduler job (§7.6)** | FR-03, FR-09, NFR-02, OCL-6/7 | 11am job (or a direct call to `run_daily_pull()` for dev testing — the real manual-refresh *endpoint* isn't built until Phase 4) populates cache from all 5 mocked sources; midnight job purges the cache and logs `CACHE_PURGED` |
| **3** | Digest dispatch: `EmailDigestService` + mock SendGrid | FR-04, NFR-01, OCL-8 | Mock digest HTML lands in `outbox/` for every EMAIL subscriber |
| **4** | Dashboard frontend: sector filter + keyword search, manual refresh button | FR-05, FR-06, UC-3 (search half), UC-5, OCL-9 | Dashboard shows today's cache, refresh re-triggers ingestion |
| **5** | AI assistant: `AIAssistant` + mock Gemini/SerpAPI, injection defense | FR-07, FR-08, MUC-2, OCL-5/B3 | Injection payloads rejected + logged; legitimate summary + web-search-fallback both work end to end |
| **6** | Account prefs + password/email change (UC-6) + Admin panel (UC-7 audit log view w/ full `AuditFilter`, UC-8 deactivate, force-unlock) | FR-10, RBAC | Admin-only routes reject non-admins with 403; password/email change invalidates+reissues the session; deactivation is irreversible via any user route |
| **7** | Hardening: IP rate limiter, CSP headers, HSTS, structured logging, Dockerfile prod hardening | TM-01/03/07 closure | Security checklist (§8) fully checked off |
| **8 (Future Work)** | STRIDE on AI assistant (MUC-2), real API key cutover, device/IP session binding, full email verification flow, cloud deployment, WCAG pass | — | Explicitly a "Future Work" slide, not a code deliverable |

---

## 15. Open Decisions Made in This Spec (for the record)

- Session tokens: opaque + server-side, httpOnly cookie — not JWT.
- `AccountStatus` extended to include `DEACTIVATED`.
- Email verification (`PendingVerification`) deferred to Future Work.
- Basic IP rate limiting added now; full CAPTCHA deferred.
- Constant-delay timing-attack defense (all three login outcomes, not just
  unknown email) and atomic-counter fix folded into Phase 1 rather than
  left as residual risk.
- OCL-10 formalized and enforced from Phase 1 onward.

---

## 16. What's Explicitly Out of Scope Right Now

- MUC-2 STRIDE analysis (flagged Deliverable 6 future work)
- Real third-party credentials / production deployment
- Full CAPTCHA/IP-reputation vendor integration
- Device-fingerprint-bound sessions
- WCAG 2.1 accessibility audit
