# FeedForge — Deliverable 2: Secure Object Design

*Reconstructed for repo traceability from `FEEDFORGE_BUILD_SPEC.md` §6 and §10. Formal OCL syntax below is derived from the build spec's informal constraint registry plus the shipped implementation semantics — treat as a faithful formalization, not a verified reproduction of the original submitted OCL wording.*

## 1. Context

This deliverable builds on the requirements and misuse cases from Deliverable 1 by designing the structural layer: the persisted classes, their relationships, and the formal invariants that enforce security policy independently of any single code path. Every class and constraint below maps back to a specific FR/NFR or misuse case from D1.

Two class categories exist by design (C-03): a small **persisted** set (User, UserAccount, SessionToken, SubscriptionPreference, AuditEntry) backed by PostgreSQL, and an explicitly **ephemeral** set (Article, ArticleCache) that never touches the database — the data-minimization commitment is structural, not procedural.

## 2. Traceability Matrix

| Class | Stereotype | NFR(s) | Misuse Case(s) | What It Protects |
|---|---|---|---|---|
| User | «IdentityProvider» | NFR-03 | MUC-1, MUC-3 | bcrypt password hash, failed-attempt counter, lockout state, role |
| SessionToken | «SecureBoundary» | NFR-03 | MUC-4 | Opaque, server-side-validated token — stolen-token replay defense |
| UserAccount | «Asset» | NFR-03 | MUC-4 | Bulk session invalidation on logout / password change |
| SubscriptionPreference | «Asset» | FR-02 | — | Sector & delivery-method preferences |
| Article | «Ephemeral» | C-03 | — | Never persisted to Postgres — in-memory only |
| ArticleCache | «Ephemeral» | C-03, NFR-02 | — | Purged at midnight; validated-write-only cache |
| AuditEntry | «AuditLog» | NFR-03 | MUC-1..4 | Append-only, sanitized, admin-only read |

### Stereotype Key

| Stereotype | Meaning |
|---|---|
| «IdentityProvider» | Manages credentials, authentication state, and role |
| «SecureBoundary» | Isolates a security-critical token/session from application logic |
| «Asset» | Business data with owner-scoped, RBAC-aware write access |
| «Ephemeral» | Never persisted past the current calendar day — no database table |
| «AuditLog» | Append-only event store — no update/delete method exists on this class |

## 3. Secured UML Class Diagram

```mermaid
classDiagram
    class User {
        <<IdentityProvider>>
        -id: Integer
        -email: String
        -passwordHash: String
        -failedLoginAttempts: Integer
        -accountStatus: AccountStatus
        -lockoutExpiry: DateTime
        -role: Role
        -createdAt: DateTime
        +hashPassword(password, cost) String
        +verifyPassword(password) Boolean
        +incrementFailedAttempts() Tuple
    }

    class UserAccount {
        <<Asset>>
        -accountId: Integer
        -userId: Integer
        -createdAt: DateTime
        -lastLogin: DateTime
        -deliveryMethod: DeliveryMethod
        +logout() void
        +updatePreference(method) void
    }

    class SessionToken {
        <<SecureBoundary>>
        -tokenId: Integer
        -userId: Integer
        -tokenValue: String
        -issuedAt: DateTime
        -expiresAt: DateTime
        -isValid: Boolean
        +issue(userId, ttl) Tuple
        +invalidate() void
        +isExpired() Boolean
    }

    class SubscriptionPreference {
        <<Asset>>
        -preferenceId: Integer
        -userId: Integer
        -sectors: List~Sector~
        -deliveryMethod: DeliveryMethod
        +getSectors() List~Sector~
        +updateSectors(sectors) void
    }

    class Article {
        <<Ephemeral>>
        -articleId: String
        -title: String
        -body: String
        -sourceApi: String
        -sector: Sector
        -publishedAt: DateTime
        +getSummary() String
    }

    class ArticleCache {
        <<Ephemeral>>
        -articles: Map~Sector, List~Article~~
        -cacheDate: Date
        -lastRefreshed: DateTime
        +addArticles(articles) void
        +purge() void
        +isStale() Boolean
    }

    class AuditEntry {
        <<AuditLog>>
        -id: Integer
        -type: SecurityEventType
        -details: String
        -actor: String
        -ip: String
        -timestamp: DateTime
    }

    User "1" --> "1" UserAccount : has
    User "1" --> "1" SubscriptionPreference : has
    User "1" --> "*" SessionToken : issues
    ArticleCache "1" o-- "*" Article : caches
```

## 4. Class Descriptions

**User «IdentityProvider»**
The identity anchor for every actor. Stores a bcrypt hash (never plaintext), a failed-login counter, and role/status. `incrementFailedAttempts()` is the only method that can transition `accountStatus` to `LOCKED`, and it does so atomically with the counter increment (closes the TOCTOU race documented in D5).

**SessionToken «SecureBoundary»**
Opaque, cryptographically random, hashed at rest (SHA-256, not bcrypt — validated on every request, so it must stay cheap). `invalidate()` is one-directional; nothing in this codebase ever flips `isValid` back to true.

**UserAccount «Asset»**
Owns `logout()`, the single bulk-invalidation method reused by logout, password change, and admin deactivation alike (OCL-3's actual subject).

**SubscriptionPreference «Asset»**
Ordinary owner-write data — no elevated role needed to update it, no PII beyond the foreign key to `User`.

**Article / ArticleCache «Ephemeral»**
The structural expression of C-03: there is no `Article` table in the schema at all. `ArticleCache.purge()` is the only method that empties it, called by an independent midnight job with no RBAC gate (nothing to protect — nothing user-triggered touches this method).

**AuditEntry «AuditLog»**
No update or delete method exists anywhere on this class — append-only by omission, not by a guard clause. Every write passes through `AuditLog.logSecurityEvent()`, which sanitizes `details` before insert (OCL-10).

## 5. OCL Constraints

Ten invariants formally specify the structural security rules. A runtime `security/guards.py` module evaluates these at each constraint site; any violation raises `SecurityConstraintException` and writes an `AuditEntry`.

### OCL-1 — Account Lockout
```
context User
inv AccountLockout:
  self.failedLoginAttempts >= 5 implies
    self.accountStatus = AccountStatus::LOCKED and
    self.lockoutExpiry->notEmpty()
```
*Policy: five failed attempts is the hard ceiling — beyond it, the account must be LOCKED with a future expiry set, never just counted.*

### OCL-2 — Password Hash Format
```
context User
inv PasswordHashFormat:
  self.passwordHash->notEmpty() and
  self.passwordHash.size() >= 60 and
  self.passwordHash.startsWith('$2b$')
```
*Policy: the hash column can never hold anything but a genuine bcrypt digest — catches an accidental plaintext write structurally.*

### OCL-3 — Logout Invalidates Every Session
```
context UserAccount::logout()
post LogoutInvalidatesAllSessions:
  SessionToken.allInstances()->select(s | s.userId = self.userId)
    ->forAll(s | s.isValid = false)
```
*Policy: logout is a bulk operation — every session for the account ends, not just the one that requested it.*

### OCL-4 — Audit Log Read Is Admin-Only
```
context AuditLog::getEntries(limit: Integer, offset: Integer): Sequence(AuditEntry)
pre AdminOnlyRead:
  User.allInstances()->exists(u | u.isCurrentUser() and u.role = Role::ADMIN)
```
*Policy: the append-only guarantee is worthless if anyone can read it — read access is as tightly gated as write access is structurally forced.*

### OCL-5 — AI Input Sanitization Gate
```
context AIAssistant::summarize(article: Article, query: String): String
pre SanitizedInputGate:
  query->isEmpty() or
  (query.size() <= maxInputLength and not query.matchesInjectionPattern())
```
*Policy: no query reaches the model without passing size and injection-pattern checks first (NFR-05, MUC-2).*

### OCL-6 — Stale Cache Is Empty
```
context ArticleCache
inv StaleCacheIsEmpty:
  self.cacheDate <> Date::today() implies self.articles->isEmpty()
```
*Policy: the safe half of the purge guarantee — a cache dated to a prior day can never still hold articles (C-03, FR-09).*

### OCL-7 — Cache Writes Are Gated
```
context ArticleCache::addArticles(articles: Sequence(Article))
pre AllArticlesValidated:
  articles->forAll(a | a.validateArticle())
```
*Policy: `addArticles()` is the only path that writes the cache, and every article in the batch must already have passed validation — no partial-trust writes.*

### OCL-8 — Digest Dispatch Contract
```
context EmailDigestService::dispatchDigests(): Integer
pre CacheFreshAndNonEmpty:
  self.cache.cacheDate = Date::today() and self.cache.articles->notEmpty()
post ExactlyOneDispatchAuditEntry:
  AuditEntry.allInstances()->size() =
    AuditEntry.allInstances()@pre->size() + 1
```
*Policy: dispatch never fires against a stale or empty cache, and every dispatch run — successful or not — leaves exactly one audit trail entry.*

### OCL-9 — Manual Refresh Requires a Valid Session
```
context IngestionPipeline::manualRefresh(requesterToken: SessionToken): Integer
pre ValidSessionRequired:
  requesterToken.isValid() and not requesterToken.isExpired()
post AuditEntryRegardlessOfOutcome:
  AuditEntry.allInstances()->size() >=
    AuditEntry.allInstances()@pre->size() + 1
```
*Policy: FR-06's manual refresh is authenticated-only, and every attempt — accepted or rejected — is audited.*

### OCL-10 — Audit Detail Sanitization
```
context AuditLog::logSecurityEvent(details: String)
pre SanitizedDetails:
  details.size() <= 512 and
  not details.matches('.*[\x00-\x1f].*')
```
*Policy: the audit log is itself a write surface — every entry is length-capped and stripped of control characters before it's ever stored.*

### OCL Summary

| ID | Context | NFR(s) | MUC(s) | Rule Summary |
|---|---|---|---|---|
| OCL-1 | User | NFR-03 | MUC-1 | Lock after 5 failed attempts |
| OCL-2 | User | NFR-03 | MUC-2 (data integrity) | Hash must be genuine bcrypt |
| OCL-3 | UserAccount | NFR-03 | MUC-4 | Logout invalidates every session |
| OCL-4 | AuditLog | NFR-03 | MUC-1..4 | Audit reads are ADMIN-only |
| OCL-5 | AIAssistant | NFR-05 | MUC-2 | AI input gated before use |
| OCL-6 | ArticleCache | C-03 | — | Stale cache is always empty |
| OCL-7 | ArticleCache | NFR-05 | — | Cache writes are validation-gated |
| OCL-8 | EmailDigestService | NFR-01 | — | Dispatch needs a fresh, non-empty cache |
| OCL-9 | IngestionPipeline | — | — | Manual refresh needs a valid session |
| OCL-10 | AuditLog | NFR-03 | MUC-1..4 | Audit details always sanitized |

## 6. Design Rationale — Misuse Case Coverage

**MUC-1 — Credential Brute-Force:** OCL-1 makes the lockout threshold a structural invariant on `User`, not a check scattered across call sites.

**MUC-2 — Prompt Injection:** OCL-5 gates every AI query at the `AIAssistant.summarize()` boundary before any prompt is constructed.

**MUC-3 — Account Enumeration:** OCL-2's hash-format invariant plus the identical-response discipline built into `AuthService` (D3) together prevent a database- or timing-level tell for whether an email exists.

**MUC-4 — Stolen Session Token Reuse:** OCL-3 forces logout (and by extension, password change) to invalidate *every* session for an account, not just the requesting one, closing the window a stolen token could otherwise exploit.