# FeedForge — Deliverable 4: Activity Diagram — Ingestion Pipeline & Digest Dispatch

*Reconstructed for repo traceability from `FEEDFORGE_BUILD_SPEC.md` §7.3 and §7.6.*

## 1. Context

Deliverable 3 covered the two *user-initiated* flows (login, AI assistant). This deliverable covers the two *system-initiated* flows: the daily ingestion-and-dispatch pipeline (FR-03, FR-04, NFR-01, NFR-02) and the independent midnight purge (FR-09, C-03). Both are triggered by the Scheduler actor from D1, not a human.

## 2. Activity Diagram — Daily Ingestion, Validation & Dispatch

Trigger: the 11am APScheduler job, **or** an authenticated manual refresh (UC-5) — the pipeline itself is trigger-agnostic; only the final dispatch step is gated on which trigger fired.

```mermaid
flowchart TD
    Start([Trigger: 11am scheduler\nOR authenticated manual refresh]) --> SessionGate{Manual refresh?}
    SessionGate -- yes --> Validate[validate_session\nOCL-9 precondition]
    Validate -- invalid/missing --> DenyAudit[Audit: REFRESH_DENIED\nregardless of outcome] --> End1([401 — pipeline never runs])
    Validate -- valid --> TriggerAudit[Audit: REFRESH_TRIGGERED] --> Fork
    SessionGate -- no, scheduled --> Fork

    Fork((fork)) --> A1[NewsAPI adapter\nfetch_articles per sector]
    Fork --> A2[Guardian adapter]
    Fork --> A3[NYTimes adapter]
    Fork --> A4[GNews adapter]
    Fork --> A5[Mediastack adapter]

    A1 --> Join((join))
    A2 --> Join
    A3 --> Join
    A4 --> Join
    A5 --> Join

    Join --> PerSource{Source call\nsucceeded?}
    PerSource -- no --> LogFail[Audit: API_FETCH_FAILED\ncontinue with remaining sources] --> Normalize
    PerSource -- yes --> Normalize[normalize raw -> Article]

    Normalize --> Validate2{validate_article}
    Validate2 -- reject --> LogReject[Audit: ARTICLE_REJECTED\ndiscard] --> Collected
    Validate2 -- accept --> Sanitize[sanitize_article] --> Collected[(clean_articles)]

    Collected --> CacheWrite[ArticleCache.addArticles\nOCL-7 gate] --> LogCached[Audit: ARTICLES_CACHED\ncount + source total]

    LogCached --> ScheduledCheck{scheduled=True?}
    ScheduledCheck -- no, manual --> End2([Return articles_cached count\nno dispatch])
    ScheduledCheck -- yes --> DispatchGate{Cache fresh\n& non-empty?\nOCL-8}
    DispatchGate -- no --> End3([Skip dispatch —\nlegitimate, e.g. all sources failed today])
    DispatchGate -- yes --> Format[format_digest per subscriber] --> Send[send_email per\nEMAIL subscriber]
    Send --> LogDispatch[Audit: DIGEST_DISPATCHED\nexactly +1 entry, subscriber count] --> End4([Done])
```

**Key design decisions carried into implementation:**
- One dead source never aborts the whole pull (NFR-02's extensibility promise implies resilience too) — a per-source failure is logged and the fork/join continues with whatever succeeded.
- Dispatch (the bottom half of the diagram) only fires on `scheduled=True` — a manual refresh (UC-5) always stops after caching, never spams a digest.
- The `REFRESH_DENIED`/`REFRESH_TRIGGERED` audit write happens *before* the pipeline is ever entered, at the router layer, so OCL-9's "+1 audit entry regardless of outcome" holds even for a request that never reaches `manualRefresh()` at all.

## 3. Activity Diagram — Midnight Purge

A second, **independent** APScheduler job — not chained to the diagram above.

```mermaid
flowchart TD
    Start([Trigger: 00:00 scheduler\n— system-triggered, no RBAC gate]) --> Purge[ArticleCache.purge]
    Purge --> Clear[Discard every article,\nevery sector\nclear cacheDate + lastRefreshed]
    Clear --> LogPurge[Audit: CACHE_PURGED\nexactly +1 entry] --> End([Done])
```

**Key design decision carried into implementation:** this job has no session or RBAC gate at all — it's system-triggered, not user-triggered, so there's nothing here analogous to OCL-9's session-validation requirement. Its `CACHE_PURGED` audit entry exists specifically to serve as evidence that C-03's data-minimization commitment actually ran on schedule, not merely that the code to do so exists.

## 4. OCL Constraints Governing This Flow

Already formalized in D2 — restated here for this deliverable's traceability, since D2 covers the classes and D4 covers the flow that exercises them:

| ID | Binds | Rule Summary |
|---|---|---|
| OCL-6 | `ArticleCache` | Stale cache is always empty (closes the loop the midnight-purge activity opens) |
| OCL-7 | `ArticleCache.addArticles()` | Every article in a write batch already passed `validateArticle()` |
| OCL-8 | `EmailDigestService.dispatchDigests()` | Cache must be fresh & non-empty; dispatch writes exactly +1 audit entry |
| OCL-9 | `IngestionPipeline.manualRefresh()` | Valid session required; +1 audit entry regardless of accept/reject |

## 5. Design Rationale

**NFR-02 (extensibility):** the fork step is provider-agnostic — a sixth adapter added later means one new fork branch, not a rewrite of the join/normalize/validate chain downstream of it.

**NFR-01 (30-minute SLA):** the fork/join structure means the 5 sources are queried concurrently, not sequentially — the pipeline's wall-clock time is bounded by the slowest single source, not the sum of all five.

**C-03 (data minimization):** the midnight purge's independence from the ingestion job is deliberate — a bug in the 11am pipeline can never accidentally suppress the purge, and vice versa.