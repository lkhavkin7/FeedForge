# FeedForge — Deliverable 1: Requirements Specification & Misuse Case Analysis

*Reconstructed for repo traceability from `FEEDFORGE_BUILD_SPEC.md`'s citations. This is a best-effort reconstruction of the original coursework deliverable, not a verified copy of it — see `docs/README.md` for that caveat.*

## 1. Problem Statement

FeedForge is a daily news-digest SaaS platform. It pulls articles from five news APIs once a day, filters by user-selected sector, and delivers them via email digest or an interactive dashboard. A built-in AI assistant summarizes articles and answers follow-up questions, falling back to live web search when the article alone doesn't answer the question. The core design principle is data minimization by construction: **no article content is ever persisted** — everything is fetched fresh daily and purged at midnight, satisfying GDPR Art. 5(1)(e) without relying on a manual retention policy.

## 2. Actors

| Actor | Type | Description |
|---|---|---|
| New User | Human | Has not yet registered; can only reach `/register` and `/login`. |
| Registered User | Human | Base authenticated role; specializes into the three below. |
| — Email Subscriber | Human (specialization) | Registered User with `delivery_method = EMAIL`; receives the daily digest. |
| — Dashboard User | Human (specialization) | Registered User who browses articles and uses the AI assistant directly. |
| — Admin | Human (specialization) | Registered User with `role = ADMIN`; reviews the audit log and manages accounts. |
| Scheduler | System | Non-human actor; triggers the 11am ingestion/dispatch job and the midnight purge job. |
| External Attacker | Malicious, unauthenticated | Has no account; targets the public `/register` and `/login` endpoints. |
| Malicious User | Malicious, is-a Registered User | Has valid credentials; abuses authenticated endpoints (the AI assistant, their own account) beyond intended use. |

## 3. Functional Requirements

| ID | Requirement |
|---|---|
| FR-01 | Register and authenticate via a secure login flow. |
| FR-02 | Subscribe to one or more of 7 sectors: `TECHNOLOGY, BUSINESS, SCIENCE, POLITICS, HEALTH, SPORTS, WORLD_NEWS`. |
| FR-03 | Auto-pull from 5 APIs daily at 11am, normalize to a unified schema. |
| FR-04 | Deliver the email digest within 30 minutes of the pull. |
| FR-05 | Dashboard shows today's articles, filterable by sector and keyword. |
| FR-06 | Manual "refresh now" trigger, available to any authenticated user. |
| FR-07 | AI chat widget summarizes a selected article. |
| FR-08 | AI assistant can trigger a live web search when the article alone is insufficient to answer a follow-up question. |
| FR-09 | Discard all article data at the end of each calendar day. |
| FR-10 | Manage account preferences: sectors, delivery method, email. |

## 4. Non-Functional Requirements

| ID | Requirement | OWASP |
|---|---|---|
| NFR-01 | Full pull + dispatch completes within 30 minutes. | — |
| NFR-02 | Ingestion pipeline is extensible (a 6th news source) without changing core pipeline code. | — |
| NFR-03 | Passwords hashed with bcrypt (cost ≥ 12); account locks after 5 failed attempts in 10 minutes; sessions invalidated on logout. | A07 (Identification & Authentication Failures) |
| NFR-04 | API keys supplied via environment variables only, never hardcoded; TLS 1.2+ for all transit. | A02 (Cryptographic Failures) |
| NFR-05 | All input sanitized/parameterized before use; the AI assistant never receives raw, unsanitized user input. | A03 (Injection) |

## 5. Constraints

| ID | Constraint |
|---|---|
| C-01 | Locked technology stack: Python/FastAPI backend, React frontend, PostgreSQL, APScheduler, Docker/Compose — see Deliverable 2+ for the full stack table. |
| C-02 | Free-tier third-party services only (news APIs, Gemini, SerpAPI, SendGrid). |
| C-03 | No article persistence past the current day (GDPR Art. 5(1)(e), data minimization); only email + password hash are persisted long-term. |

## 6. Use Cases (summary — full flows in `FeedForge_UseCase_MisuseCase_Diagram.md`)

| ID | Name | Primary Actor |
|---|---|---|
| UC-1 | Register & Subscribe | New User |
| UC-2 | Receive Daily Digest | Email Subscriber, Scheduler |
| UC-3 | Search Dashboard & AI Summary | Dashboard User |
| UC-4 | Log In | Registered User |
| UC-5 | Manual Refresh | Registered User |
| UC-6 | Manage Preferences | Registered User |
| UC-7 | Admin Review Audit Log | Admin |
| UC-8 | Admin Deactivate Account | Admin |

```mermaid
graph LR
    NewUser((New User))
    RegUser((Registered User))
    EmailSub((Email Subscriber))
    DashUser((Dashboard User))
    Admin((Admin))
    Sched((Scheduler))

    NewUser --> UC1[UC-1 Register & Subscribe]
    RegUser --> UC4[UC-4 Log In]
    EmailSub --> UC2[UC-2 Receive Daily Digest]
    Sched --> UC2
    DashUser --> UC3[UC-3 Search Dashboard & AI Summary]
    RegUser --> UC5[UC-5 Manual Refresh]
    RegUser --> UC6[UC-6 Manage Preferences]
    Admin --> UC7[UC-7 Review Audit Log]
    Admin --> UC8[UC-8 Deactivate Account]
```

## 7. Misuse Cases (summary — full scenarios in `FeedForge_UseCase_MisuseCase_Diagram.md`)

| ID | Name | Threat Actor | Targets |
|---|---|---|---|
| MUC-1 | Credential Brute-Force | External Attacker | UC-4 (Log In) |
| MUC-2 | Prompt Injection | Malicious User | UC-3 (AI Assistant) |
| MUC-3 | Account Enumeration | External Attacker | UC-1, UC-4, UC-6 |
| MUC-4 | Stolen Session Token Reuse | External Attacker | Any authenticated route |

```mermaid
graph LR
    Attacker((External Attacker))
    MalUser((Malicious User))

    Attacker -.threatens.-> UC4[UC-4 Log In]
    Attacker -.threatens.-> UC1[UC-1 Register]
    Attacker -.threatens.-> UC6[UC-6 Manage Preferences]
    Attacker -.threatens.-> AnyAuth[Any authenticated route]
    MalUser -.threatens.-> UC3[UC-3 AI Assistant]

    MUC1[MUC-1 Credential Brute-Force] --- UC4
    MUC3[MUC-3 Account Enumeration] --- UC1
    MUC3 --- UC4
    MUC3 --- UC6
    MUC4[MUC-4 Stolen Session Token Reuse] --- AnyAuth
    MUC2[MUC-2 Prompt Injection] --- UC3
```

## 8. Traceability Forward

This deliverable is the source material for:
- **D2** (Secure Object Design) — structures FR/NFR/MUC into classes, stereotypes, and OCL invariants.
- **D3** (Sequence & State Diagrams) — details UC-4's login flow and UC-3's AI-assistant flow behaviorally.
- **D4** (Activity Diagram) — details UC-2/UC-5's ingestion and dispatch flow.
- **D5** (Threat Model) — runs STRIDE against D3's login/lockout sequence diagram specifically.

Every downstream deliverable and the engineering build spec cite back to the FR/NFR/UC/MUC IDs defined here — do not renumber them in later documents.