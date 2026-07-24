# FeedForge — Deliverable 3: Behavioral Design — Sequence & State Diagrams

*Reconstructed for repo traceability from `FEEDFORGE_BUILD_SPEC.md` §7.1, §7.2, §7.4, and §10's OCL-B registry.*

## 1. Context

Deliverable 2 fixed the structural shape of the security-relevant classes. This deliverable specifies their *behavior*: the two flows that D5's threat model is run against (login/lockout and the AI assistant), plus the account state machine that governs which of those behaviors is even reachable at a given moment.

## 2. Sequence Diagram 1 — Login & Lockout

Covers UC-4, defends MUC-1 and MUC-3, and is the exact flow D5 runs STRIDE against.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Auth Router
    participant S as AuthService
    participant U as User (DB)
    participant T as SessionToken
    participant A as AuditLog

    C->>R: POST /login {email, password}
    R->>S: login(email, password, ip)
    S->>S: sanitize_input(email, password)
    S->>U: lookup_by_email(email)

    opt record found AND locked AND lockoutExpiry <= now()
        S->>U: lazy unlock — accountStatus=ACTIVE, failedLoginAttempts=0
        Note over S,U: not audited here — OCL-B1/B2 require exactly +1 entry,<br/>and this transition isn't one of the branches below
    end

    alt no record found
        S->>S: await FIXED_AUTH_DELAY
        S->>A: log(LOGIN_FAILURE, actor=email)
        S-->>R: LoginResult(failure)
        R-->>C: 401 generic
    else record found, still LOCKED
        S->>S: await FIXED_AUTH_DELAY
        S->>A: log(LOGIN_BLOCKED_LOCKED, actor=userId)
        S-->>R: LoginResult(failure)
        R-->>C: 401 generic
    else record found, DEACTIVATED
        S->>S: await FIXED_AUTH_DELAY
        S->>A: log(LOGIN_BLOCKED_DEACTIVATED, actor=userId)
        S-->>R: LoginResult(failure)
        R-->>C: 401 generic
    else record found, unlocked
        par verify concurrently with delay
            S->>U: verify_password(password)
        and
            S->>S: await FIXED_AUTH_DELAY
        end
        alt password wrong
            S->>U: incrementFailedAttempts() [atomic UPDATE...RETURNING]
            alt count reached 5
                S->>A: log(ACCOUNT_LOCKED, actor=userId)
            else still below threshold
                S->>A: log(LOGIN_FAILURE, actor=userId)
            end
            S-->>R: LoginResult(failure)
            R-->>C: 401 generic
        else password correct
            S->>U: failedLoginAttempts = 0
            S->>T: issue(userId, ttl=24h)
            T-->>S: SessionToken, rawToken
            S->>A: log(LOGIN_SUCCESS, actor=userId)
            S-->>R: LoginResult(success, rawToken)
            R-->>C: 200 + Set-Cookie(httpOnly, Secure*, SameSite=Strict)
        end
    end
```
*\*Secure flag is gated on `MOCK_MODE=false` — see D2's `SessionToken` note; local dev runs over plain HTTP.*

**Key design decisions carried into implementation:**
- The same artificial delay is applied on **every** branch (unknown email, locked, deactivated, wrong password) so response time never distinguishes them — a deliberate correction from an earlier draft that only delayed the unknown-email case.
- `incrementFailedAttempts()` is a single atomic `UPDATE ... RETURNING`, never a separate read-then-write — this is what closes the counter race D5 flags as TM-04.
- Exactly one `AuditEntry` is written per call, on every branch (OCL-B1/B2's postcondition).

## 3. Sequence Diagram 2 — AI Assistant / Prompt Injection Defense

Covers UC-3 (FR-07, FR-08), defends MUC-2.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Assistant Router
    participant Auth as AuthService
    participant AI as AIAssistant
    participant IS as InputSanitizer
    participant G as GeminiClient
    participant Serp as SerpAPIClient
    participant A as AuditLog

    C->>R: POST /assistant/ask {articleId, question}
    R->>Auth: validate_session(cookie)
    Auth-->>R: SessionToken or 401
    R->>AI: summarize(article, query, actor)

    alt query provided
        AI->>IS: validate_ai_query(query)
        alt rejected — size violation or injection pattern
            AI->>A: log(PROMPT_INJECTION_ATTEMPT, details="hash(query)=...")
            Note over AI,A: raw payload never logged — only its hash
            AI-->>R: SecurityConstraintException
            R-->>C: 400 generic
        else accepted
            AI->>IS: sanitize_ai_query(query)
            IS-->>AI: sanitizedQuery
        end
    end

    AI->>G: answer(article, sanitizedQuery, systemPrompt) 
    Note over AI,G: prompt = systemPrompt (fixed) + article + sanitizedQuery
    G-->>AI: answer

    opt answer indicates article alone is insufficient
        AI->>Serp: search(sanitizedQuery)
        Serp-->>AI: snippets
        AI->>A: log(SERP_SEARCH_TRIGGERED, actor)
    end

    AI->>A: log(AI_SUMMARY_GENERATED, actor)
    AI-->>R: final answer
    R-->>C: 200 {answer}
```

**Key design decisions carried into implementation:**
- `SYSTEM_PROMPT` is a fixed, never-reassigned constant — OCL-B3's "systemPrompt unchanged" postcondition holds by construction, not by a runtime check.
- The rejected-query audit entry logs a **hash** of the query, never the raw attempted payload — the injection attempt is evidenced without the log itself becoming a record of the attack text.
- A successful web-search fallback writes a *second*, separate audit entry (`SERP_SEARCH_TRIGGERED`) alongside the base `AI_SUMMARY_GENERATED` entry — two different facts, two different entries, same pattern as OCL-9's authorization-vs-bookkeeping split.

## 4. User Account State Machine

Covers the lifecycle referenced across UC-4, UC-6, UC-8.

```mermaid
stateDiagram-v2
    [*] --> Active: register()
    Active --> Locked: 5th failed login (OCL-1/OCL-B2)
    Locked --> Active: lazy unlock at next login attempt,\nlockoutExpiry elapsed (10 min)
    Active --> Deactivated: admin deactivate (UC-8)
    Locked --> Deactivated: admin deactivate (UC-8)
    Deactivated --> [*]: irreversible via any\nuser-facing route
    Locked --> Active: admin force-unlock (bonus action)
```

```mermaid
stateDiagram-v2
    [*] --> NoSession
    NoSession --> LoggedIn: login() success (OCL-B1)
    LoggedIn --> NoSession: logout() (OCL-3)
    LoggedIn --> SessionExpired: expiresAt reached
    SessionExpired --> [*]
    LoggedIn --> NoSession: password changed\n(bulk invalidate + reissue)
```

*The two diagrams are orthogonal: `accountStatus` governs whether `login()` can succeed at all; the session diagram governs what happens after it does. A `DEACTIVATED` account's sessions are also force-invalidated the moment deactivation occurs — see D2 §4, `UserAccount.logout()`.*

**⚠ Decisions carried into implementation:**
- `DEACTIVATED` was added beyond the two states this diagram would otherwise show (`ACTIVE`/`LOCKED`) because UC-8 requires an irreversible admin action with no equivalent in a two-state model.
- The 10-minute unlock is **lazy** — checked at the next login attempt, not by a background timer. There is no "auto-unlock" job to build or to threat-model separately.
- A `PendingVerification` state (email confirmation) was considered and explicitly deferred to Future Work — Register transitions a new user straight to `ACTIVE`.

## 5. OCL Behavioral Contracts

These four constraints bind the *methods* shown in the sequence diagrams above (as opposed to D2's structural invariants on the classes themselves).

### OCL-B1 — Successful Login Contract
```
context AuthService::login(email: String, password: String): LoginResult
pre ActiveAccountBelowThreshold:
  self.accountStatus = AccountStatus::ACTIVE and
  self.failedLoginAttempts < 5 and
  self.verifyPassword(password)
post SuccessfulLoginResult:
  result.token->notEmpty() and not result.token.isExpired() and
  self.failedLoginAttempts = 0 and
  AuditEntry.allInstances()->size() = AuditEntry.allInstances()@pre->size() + 1
```

### OCL-B2 — Fifth-Failure Lockout Transition
```
context AuthService::login(email: String, password: String): LoginResult
pre FifthFailedAttempt:
  self.failedLoginAttempts@pre = 4 and not self.verifyPassword(password)
post LockedOnFifthFailure:
  self.accountStatus = AccountStatus::LOCKED and
  self.lockoutExpiry > DateTime::now() and
  self.failedLoginAttempts = 5 and
  result.token->isEmpty() and
  AuditEntry.allInstances()->size() = AuditEntry.allInstances()@pre->size() + 1
```

### OCL-B3 — AI Assistant Contract
```
context AIAssistant::summarize(article: Article, query: String): String
pre ValidSessionAndSanitizedInput:
  Session::current().isValid() and
  (query->isEmpty() or InputSanitizer::validate(query))
post NonEmptyResultAndUnchangedPrompt:
  result->notEmpty() and
  AIAssistant::SYSTEM_PROMPT = AIAssistant::SYSTEM_PROMPT@pre and
  AuditEntry.allInstances()->size() >= AuditEntry.allInstances()@pre->size() + 1
```

### OCL-B4 — Session Validation Contract
```
context AuthService::validateSession(tokenValue: String): Boolean
post ValidOnlyIfUnexpiredAndNotInvalidated:
  result = true implies
    (SessionToken.allInstances()->exists(t |
       t.tokenValue = tokenValue.hash() and t.isValid and not t.isExpired()))
post RejectionsAreAudited:
  result = false and tokenMatchesAKnownRow implies
    AuditEntry.allInstances()->size() = AuditEntry.allInstances()@pre->size() + 1
post InvalidatedNeverRevalidates:
  SessionToken.allInstances()->select(t | t.tokenValue = tokenValue.hash())
    ->forAll(t | not t.isValid implies self.validateSession(tokenValue) = false)
```