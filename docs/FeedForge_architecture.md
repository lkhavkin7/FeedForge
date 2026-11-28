# FeedForge: current-state architecture

Source of truth for how the project is built today. Every diagram below is Mermaid text, so a change to the code means a one-line edit here.

How to read the arrows

- Solid arrow = a real call, import, or data flow that exists in the code.
- Dashed arrow = a lazy import (done inside a function) or a type-checking-only import.
- Dashed red box = a component that does not exist today (a gap).

Covered: every file under `backend/app/`, `backend/alembic/`, `docker-compose.yml`, the email template, and the frontend `src/` files that call the API. Not covered: `backend/tests/`, `docs/`, fixtures JSON contents, CSS.

Contents

1. System overview (what runs where)
2. Startup sequence
3. Module import map (file by file, in three parts)
4. Database tables
5. Classes: models, article cache, enums
6. Classes: services, security, config
7. Classes: adapters and external clients
8. Routes to handlers to services
9. AuthService call graph
10. Scheduled job, manual refresh, digest, purge
11. AI assistant call graph
12. Frontend to API to handler
13. Which settings are read where

---

## 1. System overview

```mermaid
flowchart LR
    classDef absent stroke-dasharray: 5 4,fill:#fff,stroke:#c0392b,color:#c0392b
    classDef ext fill:#f4f4f4,stroke:#666,color:#222
    classDef store fill:#eaf2ff,stroke:#2b6cb0,color:#111

    User(["You (the only user)"])

    subgraph HOST["Your Windows machine (Docker Desktop on WSL2)"]
        Browser["Browser<br/>runs the React app"]

        subgraph COMPOSE["docker-compose.yml"]
            FE["frontend container<br/>Vite dev server :5173<br/>not on backend-net"]

            subgraph BN["backend-net (bridge network)"]
                subgraph BE["backend container :8000<br/>uvicorn --reload, one process<br/>code bind-mounted from ./backend"]
                    MW["Middleware, outermost first<br/>CORS, HTTPS redirect (only if behind_tls_proxy),<br/>security headers, slowapi"]
                    RT["Routers<br/>auth, dashboard, assistant, account, admin"]
                    SV["Services<br/>auth_service, ingestion_pipeline, ai_assistant,<br/>email_digest_service, audit_log, input_sanitizer"]
                    MEM["In-memory state<br/>ArticleCache, rate-limit counters"]:::store
                    SCH["APScheduler<br/>pull job 11:00, purge job midnight<br/>(UTC unless SCHEDULER_TIMEZONE is set)"]
                end
                DB[("db container<br/>Postgres 16 :5432, not published<br/>users, user_accounts, subscription_preferences,<br/>session_tokens, audit_entries")]:::store
            end
        end

        VOL[("volume<br/>feedforge_pgdata")]:::store
        OUT["./outbox folder<br/>mock-mode digest HTML files"]:::store
    end

    subgraph EXT["External services (outbound HTTPS from backend)"]
        NEWS["News APIs<br/>NewsAPI, Guardian, NYTimes,<br/>GNews, MediaStack"]:::ext
        GEM["Gemini"]:::ext
        SERP["SerpAPI"]:::ext
        SEND["SendGrid"]:::ext
    end

    subgraph ABSENT["Not present today"]
        PROXY["Reverse proxy + TLS<br/>edge / server-readiness"]:::absent
        QUEUE["Queue + worker<br/>ingestion and AI calls run inline"]:::absent
        STORE["Persistent article store<br/>articles exist only in ArticleCache"]:::absent
        OBS["Metrics, tracing, ingestion alert,<br/>real health check"]:::absent
        CICD["CI/CD pipeline + infrastructure as code"]:::absent
    end

    User --> Browser
    Browser -->|"loads the page :5173"| FE
    Browser -->|"API calls with session cookie, localhost:8000"| MW
    MW --> RT
    RT --> SV
    SV --> MEM
    SCH -->|"triggers"| SV
    SV -->|"SQL through SQLAlchemy pool"| DB
    DB --- VOL
    SV -->|"5 adapters"| NEWS
    SV --> GEM
    SV --> SERP
    SV --> SEND
    SV -->|"mock mode"| OUT

    Browser -.-> PROXY
    PROXY -.-> MW
    SCH -.-> QUEUE
    MEM -.-> STORE
    STORE -.-> DB
```

---

## 2. Startup sequence

```mermaid
flowchart TD
    A["docker compose up"] --> B["db container starts<br/>first creation only: runs backend/db_init/*.sql<br/>(001_create_test_db.sql)"]
    B --> C{"db healthcheck<br/>pg_isready passes?"}
    C -->|"yes"| D["backend container starts"]
    C -->|"no, retries up to 10"| C
    D --> E["alembic upgrade head<br/>alembic/env.py imports config, db.session.Base, app.models<br/>runs 0001_phase1_security_spine.upgrade()"]
    E --> F["python -m app.db.seed<br/>seed_admin(): create admin User, UserAccount,<br/>SubscriptionPreference if the email is missing"]
    F --> G["uvicorn app.main:app --reload"]
    G --> H1["main.py import time: configure_logging()"]
    H1 --> H2["get_settings() (cached)"]
    H2 --> H3["import app.jobs.scheduler<br/>builds IngestionPipeline, EmailDigestService,<br/>sets ingestion_pipeline.dispatch_hook"]
    H3 --> H4["create_scheduler()<br/>adds daily_ingestion 11:00 and midnight_purge 00:00"]
    H4 --> H5["FastAPI(lifespan=lifespan)"]
    H5 --> H6["middleware added in this order:<br/>SlowAPI, SecurityHeaders, HTTPSRedirect if behind_tls_proxy, CORS<br/>(last added runs first on a request)"]
    H6 --> H7["include_router: auth, dashboard, assistant, account, admin<br/>plus GET /health"]
    H7 --> I["lifespan startup: scheduler.start()"]
    I --> J["serving on :8000"]
    D --> K["frontend container: npm run dev<br/>Vite serves the React app on :5173"]
    K --> J
```

---

## 3. Module import map

Each arrow reads "this file imports that file". Six shared files are imported almost everywhere, so drawing them as arrows turns the picture into a hairball. They are in the table first, and the three diagrams after it show every other import.

### 3.0 The shared files (imported by many)

| Shared file | Importers | Who imports it |
|---|---|---|
| `config.py` | 14 | `main.py`, `security/headers.py`, `routers/auth.py`, `routers/account.py`, `services/auth_service.py`, `db/session.py`, `db/seed.py`, `jobs/scheduler.py`, `adapters/news/base.py`, the five news adapters, `adapters/gemini_client.py`, `adapters/serpapi_client.py`, `adapters/sendgrid_client.py`, `alembic/env.py` |
| `db/session.py` | 14 | `routers/deps.py`, `routers/auth.py`, `routers/dashboard.py`, `routers/assistant.py`, `routers/account.py`, `routers/admin.py`, `models/user.py`, `models/account.py`, `models/session_token.py`, `models/subscription.py`, `models/audit.py`, `db/seed.py`, `jobs/scheduler.py`, `alembic/env.py` |
| `models/enums.py` | 18 | `security/guards.py`, `routers/deps.py`, `routers/dashboard.py`, `routers/account.py`, `services/auth_service.py`, `services/audit_log.py`, `services/ingestion_pipeline.py`, `services/ai_assistant.py`, `services/email_digest_service.py`, `models/user.py`, `models/account.py`, `models/subscription.py`, `models/article.py`, `models/article_cache.py`, `db/seed.py`, `jobs/scheduler.py`, `adapters/news/base.py`, the five news adapters |
| `security/guards.py` | 6 | `routers/assistant.py`, `services/audit_log.py (lazy or type-check-only)`, `services/ingestion_pipeline.py`, `services/ai_assistant.py`, `services/email_digest_service.py`, `models/article_cache.py` |
| `services/audit_log.py` | 9 | `security/guards.py (lazy or type-check-only)`, `routers/dashboard.py`, `routers/admin.py`, `services/auth_service.py`, `services/ingestion_pipeline.py`, `services/ai_assistant.py`, `services/email_digest_service.py`, `models/article_cache.py`, `jobs/scheduler.py` |
| `services/input_sanitizer.py` | 6 | `routers/dashboard.py`, `services/auth_service.py`, `services/audit_log.py`, `services/ingestion_pipeline.py`, `services/ai_assistant.py`, `models/article_cache.py` |

Imports between the shared files themselves: `audit_log.py` imports `input_sanitizer.py` and `models/enums.py`; `guards.py` imports `models/enums.py` and, only for type checking, `audit_log.py`; `audit_log.py` imports `guards.py` lazily, inside `get_entries`, to avoid a circular import; `db/session.py` imports `config.py`.

### 3.1 Entry point and routers

```mermaid
flowchart LR
    subgraph sg_app_["app/"]
        logcfg["logging_config.py"]
        main["main.py"]
    end
    subgraph sg_app_jobs_["app/jobs/"]
        j_sched["scheduler.py"]
    end
    subgraph sg_app_models_["app/models/"]
        m_cache["article_cache.py"]
        m_user["user.py"]
    end
    subgraph sg_app_routers_["app/routers/"]
        r_acct["account.py"]
        r_admin["admin.py"]
        r_asst["assistant.py"]
        r_auth["auth.py"]
        r_dash["dashboard.py"]
        r_deps["deps.py"]
    end
    subgraph sg_app_schemas_["app/schemas/"]
        s_acct["account.py"]
        s_admin["admin.py"]
        s_asst["assistant.py"]
        s_auth["auth.py"]
        s_common["common.py"]
        s_dash["dashboard.py"]
    end
    subgraph sg_app_security_["app/security/"]
        sec_hdr["headers.py"]
        sec_rl["rate_limit.py"]
    end
    subgraph sg_app_services_["app/services/"]
        svc_ai["ai_assistant.py"]
        svc_auth["auth_service.py"]
    end
    main --> logcfg
    main --> j_sched
    main --> r_auth
    main --> r_dash
    main --> r_asst
    main --> r_acct
    main --> r_admin
    main --> sec_hdr
    main --> sec_rl
    r_deps --> m_user
    r_deps --> svc_auth
    r_auth --> r_deps
    r_auth --> s_auth
    r_auth --> sec_rl
    r_auth --> svc_auth
    r_dash --> j_sched
    r_dash --> m_cache
    r_dash --> r_deps
    r_dash --> s_dash
    r_dash --> svc_auth
    r_asst --> m_cache
    r_asst --> m_user
    r_asst --> r_deps
    r_asst --> s_asst
    r_asst --> sec_rl
    r_asst --> svc_ai
    r_acct --> m_user
    r_acct --> r_deps
    r_acct --> s_acct
    r_acct --> s_common
    r_acct --> svc_auth
    r_admin --> m_user
    r_admin --> r_deps
    r_admin --> s_admin
    r_admin --> s_common
    r_admin --> sec_rl
    r_admin --> svc_auth
```

### 3.2 Services

```mermaid
flowchart LR
    subgraph sg_app_adapters_["app/adapters/"]
        a_gem["gemini_client.py"]
        a_send["sendgrid_client.py"]
        a_serp["serpapi_client.py"]
    end
    subgraph sg_app_adapters_news_["app/adapters/news/"]
        n_base["base.py"]
        n_init["__init__.py"]
    end
    subgraph sg_app_models_["app/models/"]
        m_acct["account.py"]
        m_article["article.py"]
        m_audit["audit.py"]
        m_cache["article_cache.py"]
        m_sess["session_token.py"]
        m_sub["subscription.py"]
        m_user["user.py"]
    end
    subgraph sg_app_schemas_["app/schemas/"]
        s_admin["admin.py"]
    end
    subgraph sg_app_services_["app/services/"]
        svc_ai["ai_assistant.py"]
        svc_audit["audit_log.py"]
        svc_auth["auth_service.py"]
        svc_ing["ingestion_pipeline.py"]
        svc_mail["email_digest_service.py"]
        svc_san["input_sanitizer.py"]
    end
    svc_auth --> m_acct
    svc_auth --> m_sess
    svc_auth --> m_sub
    svc_auth --> m_user
    svc_audit --> m_audit
    svc_audit --> m_user
    svc_audit -.->|"type checking only"| s_admin
    svc_san -.->|"type checking only"| m_article
    svc_ing --> n_init
    svc_ing --> n_base
    svc_ing --> m_article
    svc_ing --> m_cache
    svc_ing --> m_sess
    svc_ai --> a_gem
    svc_ai --> a_serp
    svc_ai --> m_article
    svc_mail --> a_send
    svc_mail --> m_acct
    svc_mail --> m_cache
    svc_mail --> m_sub
    svc_mail --> m_user
```

### 3.3 Models, database, jobs, adapters, migrations

```mermaid
flowchart LR
    subgraph sg_alembic_["alembic/"]
        al_env["env.py"]
    end
    subgraph sg_app_["app/"]
        logcfg["logging_config.py"]
    end
    subgraph sg_app_adapters_["app/adapters/"]
        a_gem["gemini_client.py"]
    end
    subgraph sg_app_adapters_news_["app/adapters/news/"]
        FIVE["the five news adapters"]
        n_base["base.py"]
        n_init["__init__.py"]
    end
    subgraph sg_app_db_["app/db/"]
        db_seed["seed.py"]
    end
    subgraph sg_app_jobs_["app/jobs/"]
        j_once["run_once.py"]
        j_sched["scheduler.py"]
    end
    subgraph sg_app_models_["app/models/"]
        m_acct["account.py"]
        m_article["article.py"]
        m_audit["audit.py"]
        m_cache["article_cache.py"]
        m_init["__init__.py"]
        m_sess["session_token.py"]
        m_sub["subscription.py"]
        m_user["user.py"]
    end
    subgraph sg_app_services_["app/services/"]
        svc_ing["ingestion_pipeline.py"]
        svc_mail["email_digest_service.py"]
    end
    m_init --> m_acct
    m_init --> m_audit
    m_init --> m_sess
    m_init --> m_sub
    m_init --> m_user
    m_acct --> m_sess
    m_cache --> m_article
    db_seed --> logcfg
    db_seed --> m_acct
    db_seed --> m_sub
    db_seed --> m_user
    j_sched --> m_cache
    j_sched --> svc_mail
    j_sched --> svc_ing
    j_once --> j_sched
    n_init --> FIVE
    FIVE --> n_base
    a_gem --> m_article
    al_env --> m_init
```

Things the import map shows that are easy to miss:

- `models/article_cache.py` imports from `services/` and `security/`, so a model file depends on the layer above it.
- `jobs/scheduler.py` is imported by `routers/dashboard.py` just to reach the shared `ingestion_pipeline` object.
- `config.py` and `db/session.py` each have 14 importers, and `models/enums.py` has 18.

---

## 4. Database tables

Created by `alembic/versions/0001_phase1_security_spine.py`. The migration also adds CHECK constraints on `account_status`, `role`, and `delivery_method`, plus indexes on `users.email`, `session_tokens.user_id`, `session_tokens.token_value`, and `audit_entries.type`, `actor`, `timestamp`.

`Article` is not a table. It is a frozen dataclass held in memory by `ArticleCache`.

```mermaid
erDiagram
    users ||--o| user_accounts : "has one"
    users ||--o| subscription_preferences : "has one"
    users ||--o{ session_tokens : "has many"
    audit_entries }o..o| users : "actor is text, not a foreign key"

    users {
        int id PK
        string email UK "max 255, lowercase"
        string password_hash "bcrypt, 60 chars"
        int failed_login_attempts
        string account_status "ACTIVE, LOCKED, DEACTIVATED"
        datetime lockout_expiry "nullable"
        string role "USER or ADMIN"
        datetime created_at
    }

    user_accounts {
        int account_id PK
        int user_id FK "unique"
        datetime created_at
        datetime last_login "nullable"
        string delivery_method "EMAIL or DASHBOARD"
    }

    session_tokens {
        int token_id PK
        int user_id FK
        string token_value UK "SHA-256 hash, never the raw token"
        datetime issued_at
        datetime expires_at
        boolean is_valid
    }

    subscription_preferences {
        int preference_id PK
        int user_id FK "unique"
        array sectors "list of sector names"
        string delivery_method "duplicate of user_accounts field"
    }

    audit_entries {
        int id PK
        string type "SecurityEventType value"
        string details "max 512, sanitized"
        string actor "user id or attempted email"
        string ip "nullable"
        datetime timestamp
    }
```

---

## 5. Classes: models, article cache, enums

```mermaid
classDiagram
    direction LR

    class Base {
        <<DeclarativeBase>>
        db/session.py
    }

    class User {
        <<table users>>
        +int id
        +str email
        +str password_hash
        +int failed_login_attempts
        +str account_status
        +datetime lockout_expiry
        +str role
        +datetime created_at
        +hash_password(password, cost)$ str
        +verify_password(password) bool
        +increment_failed_attempts(db, user_id, threshold, window_minutes)$ tuple
        +get_by_email(db, email)$ User
    }

    class UserAccount {
        <<table user_accounts>>
        +int account_id
        +int user_id
        +datetime created_at
        +datetime last_login
        +str delivery_method
        +logout(db) None
        +update_preference(delivery_method) None
    }

    class SessionToken {
        <<table session_tokens>>
        +int token_id
        +int user_id
        +str token_value
        +datetime issued_at
        +datetime expires_at
        +bool is_valid
        +hash_token(raw_token)$ str
        +issue(db, user_id, ttl_hours)$ tuple
        +invalidate() None
        +is_expired() bool
    }

    class SubscriptionPreference {
        <<table subscription_preferences>>
        +int preference_id
        +int user_id
        +list sectors
        +str delivery_method
        +get_sectors() list
        +update_sectors(sectors) None
    }

    class AuditEntry {
        <<table audit_entries>>
        +int id
        +str type
        +str details
        +str actor
        +str ip
        +datetime timestamp
    }

    class Article {
        <<frozen dataclass, no table>>
        +str article_id
        +str title
        +str body
        +str source_api
        +Sector sector
        +datetime published_at
    }

    class ArticleCache {
        <<singleton article_cache, in memory>>
        -dict _articles
        -date _cache_date
        -datetime _last_refreshed
        -Lock _lock
        -AuditLog _audit_log
        +add_articles(db, articles, actor) None
        +purge() None
        +is_stale() bool
        +get_articles(sector) list
        +get_article_by_id(article_id) Article
        +cache_date() date
        +last_refreshed() datetime
    }

    class AccountStatus {
        <<enumeration>>
        ACTIVE
        LOCKED
        DEACTIVATED
    }

    class Role {
        <<enumeration>>
        USER
        ADMIN
    }

    class DeliveryMethod {
        <<enumeration>>
        EMAIL
        DASHBOARD
    }

    class Sector {
        <<enumeration>>
        TECHNOLOGY
        BUSINESS
        SCIENCE
        POLITICS
        HEALTH
        SPORTS
        WORLD_NEWS
    }

    class SecurityEventType {
        <<enumeration>>
        LOGIN_SUCCESS
        LOGIN_FAILURE
        ACCOUNT_LOCKED
        ACCOUNT_UNLOCKED
        LOGIN_BLOCKED_LOCKED
        LOGIN_BLOCKED_DEACTIVATED
        LOGOUT
        SESSION_CREATED
        SESSION_EXPIRED
        PASSWORD_CHANGED
        EMAIL_CHANGED
        ACCOUNT_CREATED
        ACCOUNT_DEACTIVATED
        API_FETCH_FAILED
        ARTICLE_REJECTED
        ARTICLES_CACHED
        CACHE_PURGED
        DIGEST_DISPATCHED
        REFRESH_DENIED
        REFRESH_TRIGGERED
        PROMPT_INJECTION_ATTEMPT
        SUSPICIOUS_ARTICLE_CONTENT_DETECTED
        AI_SUMMARY_GENERATED
        SERP_SEARCH_TRIGGERED
    }

    Base <|-- User
    Base <|-- UserAccount
    Base <|-- SessionToken
    Base <|-- SubscriptionPreference
    Base <|-- AuditEntry

    User "1" --> "0..1" UserAccount : account
    User "1" --> "0..1" SubscriptionPreference : subscription
    User "1" --> "*" SessionToken : sessions
    UserAccount ..> SessionToken : logout() invalidates all of a user's tokens

    ArticleCache "1" o-- "*" Article : holds, grouped by sector
    Article ..> Sector

    User ..> AccountStatus
    User ..> Role
    UserAccount ..> DeliveryMethod
    SubscriptionPreference ..> DeliveryMethod
    SubscriptionPreference ..> Sector
    AuditEntry ..> SecurityEventType : type holds a value of
```

---

## 6. Classes: services, security, config

```mermaid
classDiagram
    direction LR

    class AuthService {
        -AuditLog _audit_log
        +register(db, email, password, ip) None
        +login(db, email, password, ip) LoginResult
        +logout(db, token_value) None
        +validate_session(db, token_value, ip, audit_rejection) SessionToken
        +change_password(db, user, current_password, new_password, ip) str
        +change_email(db, user, current_password, new_email, ip) None
        +deactivate_account(db, target_user, actor) None
        +force_unlock_account(db, target_user, actor) None
    }

    class LoginResult {
        <<dataclass>>
        +str raw_token
        +SessionToken session
        +success() bool
    }

    class WeakPasswordError {
        <<ValueError>>
    }

    class InvalidCredentialsError {
        <<ValueError>>
    }

    class AuditLog {
        +log_security_event(db, event_type, details, actor, ip) AuditEntry
        +get_entries(db, current_user, limit, offset, filter) list
    }

    class InputSanitizer {
        <<all static methods>>
        +sanitize_email(email)$ str
        +sanitize_password(password)$ str
        +validate_password_strength(password)$ bool
        +sanitize_for_audit(details)$ str
        +sanitize_search_query(query)$ str
        +validate_ai_query(query)$ bool
        +sanitize_ai_query(query)$ str
        +sanitize_search_snippet(snippet)$ str
        +article_contains_injection_pattern(article)$ bool
        +validate_article(article)$ bool
        +sanitize_article(article)$ Article
    }

    class guards {
        <<module security/guards.py>>
        +enforce(condition, message, db, audit_log, actor, event_type, ip) None
    }

    class SecurityConstraintException {
        <<Exception>>
        +str message
    }

    class IngestionPipeline {
        -AuditLog _audit_log
        -list _adapters
        +dispatch_hook
        +run_daily_pull(db, actor, scheduled) int
        +manual_refresh(db, requester_token) int
    }

    class ingestion_pipeline_functions {
        <<module functions>>
        +normalize(raw) Article
        -_noop_dispatch_hook(db, actor) None
    }

    class AIAssistant {
        +str SYSTEM_PROMPT
        -AuditLog _audit_log
        -GeminiClient _gemini
        -SerpAPIClient _serpapi
        +summarize(db, article, query, actor) str
        -_needs_web_search(answer) bool
        -_augment_with_search(answer, snippets) str
    }

    class EmailDigestService {
        -AuditLog _audit_log
        -SendGridClient _sendgrid
        +dispatch_digests(db, actor) int
        -_get_email_subscribers(db) list
        -_format_digest(user, sectors) str
    }

    class SecurityHeadersMiddleware {
        <<starlette middleware>>
        +dispatch(request, call_next) Response
    }

    class limiter {
        <<slowapi Limiter in security/rate_limit.py>>
        key_func get_remote_address
    }

    class Settings {
        <<pydantic BaseSettings, config.py>>
        +str database_url
        +bool mock_mode
        +bool behind_tls_proxy
        +str newsapi_key
        +str guardian_api_key
        +str nytimes_api_key
        +str gnews_api_key
        +str mediastack_api_key
        +str gemini_api_key
        +str serpapi_key
        +str sendgrid_api_key
        +str sendgrid_from_address
        +int bcrypt_cost
        +int lockout_threshold
        +int lockout_window_minutes
        +int session_ttl_hours
        +str admin_email
        +str admin_password
        +str scheduler_timezone
        +str frontend_origin
    }

    class config_functions {
        <<module functions>>
        +get_settings() Settings
        +load_api_key(attr_name) str
    }

    class logging_config_functions {
        <<module logging_config.py>>
        +configure_logging(level) None
        -_RedactSecretsFilter
    }

    class scheduler_functions {
        <<module jobs/scheduler.py>>
        +run_scheduled_ingestion() None
        +run_midnight_purge() None
        +create_scheduler() AsyncIOScheduler
    }

    class deps_functions {
        <<module routers/deps.py>>
        +get_auth_service() AuthService
        +get_current_user(request, db, auth_service) User
        +get_current_admin(current_user) User
    }

    class db_functions {
        <<module db/session.py and db/seed.py>>
        +get_db() Session
        +seed_admin() None
    }

    AuthService *-- AuditLog : creates its own
    AuthService ..> InputSanitizer
    AuthService ..> LoginResult
    AuthService ..> WeakPasswordError
    AuthService ..> InvalidCredentialsError

    AuditLog ..> InputSanitizer : sanitize_for_audit
    AuditLog ..> guards : enforce, imported lazily

    guards ..> SecurityConstraintException : raises
    guards ..> AuditLog : writes event before raising

    IngestionPipeline *-- AuditLog
    IngestionPipeline ..> ingestion_pipeline_functions
    IngestionPipeline ..> InputSanitizer
    IngestionPipeline ..> guards : catches SecurityConstraintException

    AIAssistant *-- AuditLog
    AIAssistant ..> InputSanitizer
    AIAssistant ..> guards

    EmailDigestService *-- AuditLog
    EmailDigestService ..> guards

    scheduler_functions ..> IngestionPipeline : one shared instance
    scheduler_functions ..> EmailDigestService : one shared instance
    scheduler_functions ..> AuditLog

    deps_functions ..> AuthService : one shared instance
    config_functions ..> Settings
    SecurityHeadersMiddleware ..> config_functions
```

---

## 7. Classes: adapters and external clients

```mermaid
classDiagram
    direction TB

    class NewsAPIClient {
        <<abstract, adapters/news/base.py>>
        +str source_name
        +str fixture_filename
        -Settings _settings
        -list _fixture_cache
        +api_key()* str
        +fetch_articles(sector) list
        -_fetch_mock(sector) list
        -_fetch_live(sector)* list
    }

    class RawArticle {
        <<dataclass>>
        +str title
        +str body
        +str sector
        +str source_api
        +datetime published_at
        +str external_id
    }

    class base_functions {
        <<module adapters/news/base.py>>
        +parse_provider_datetime(value) datetime
        +Path FIXTURES_DIR
    }

    class NewsAPIAdapter {
        +SECTOR_QUERY
        +api_key() str
        -_fetch_live(sector) list
    }

    class GuardianAdapter {
        +SECTOR_SECTION
        +api_key() str
        -_fetch_live(sector) list
    }

    class NYTimesAdapter {
        +SECTOR_SECTION
        +api_key() str
        -_fetch_live(sector) list
    }

    class GNewsAdapter {
        +SECTOR_TOPIC
        +api_key() str
        -_fetch_live(sector) list
    }

    class MediastackAdapter {
        +SECTOR_CATEGORY
        +api_key() str
        +fetch_articles(sector) list
        -_fetch_live(sector) list
    }

    class GeminiClient {
        <<adapters/gemini_client.py>>
        +str INSUFFICIENT_ANSWER_MARKER
        -Settings _settings
        +summarize(article, system_prompt) str
        +answer(article, query, system_prompt) str
        -_mock_summarize(article) str
        -_mock_answer(article, query) str
        -_live_generate(prompt) str
    }

    class SerpAPIClient {
        <<adapters/serpapi_client.py>>
        -Settings _settings
        +search(query) list
        -_mock_search(query) list
        -_live_search(query) list
    }

    class SendGridClient {
        <<adapters/sendgrid_client.py>>
        -Settings _settings
        +send_email(to, subject, html) None
        -_write_to_outbox(to, html) None
        -_send_live(to, subject, html) None
    }

    NewsAPIClient <|-- NewsAPIAdapter
    NewsAPIClient <|-- GuardianAdapter
    NewsAPIClient <|-- NYTimesAdapter
    NewsAPIClient <|-- GNewsAdapter
    NewsAPIClient <|-- MediastackAdapter

    NewsAPIClient ..> RawArticle : returns a list of
    NewsAPIClient ..> base_functions

    note for NewsAPIClient "fetch_articles uses the sample JSON in backend/fixtures when MOCK_MODE is true OR the key is empty, even in live mode"
    note for NewsAPIAdapter "GET newsapi.org/v2/everything. Key goes in the X-Api-Key header."
    note for GuardianAdapter "GET content.guardianapis.com/search. Key goes in the URL as api-key."
    note for NYTimesAdapter "GET api.nytimes.com/svc/topstories/v2/section.json. Key goes in the URL as api-key."
    note for GNewsAdapter "GET gnews.io/api/v4/top-headlines. Key goes in the URL as apikey."
    note for MediastackAdapter "GET api.mediastack.com/v1/news. Key goes in the URL as access_key. Skips POLITICS entirely."
    note for GeminiClient "POST generativelanguage.googleapis.com, model gemini-flash-latest. Key in the x-goog-api-key header. Raises at construction if MOCK_MODE is false and the key is empty."
    note for SerpAPIClient "GET serpapi.com/search. Key goes in the URL as api_key. Raises at construction if MOCK_MODE is false and the key is empty."
    note for SendGridClient "POST api.sendgrid.com/v3/mail/send. Key goes in the Authorization header. Mock mode writes HTML files to the outbox folder."
```

---

## 8. Routes to handlers to services

Each box reads: HTTP route, then the handler function, then the first thing it calls. `needs` lists the FastAPI dependencies the handler declares. Rate limits are the `@limiter.limit` values.

```mermaid
flowchart LR
    classDef dep fill:#fff4d6,stroke:#b7791f,color:#111
    classDef nofe fill:#fdecea,stroke:#c0392b,color:#111

    subgraph DEPS["routers/deps.py (shared dependencies)"]
        d_db["get_db()<br/>db/session.py, one session per request"]:::dep
        d_svc["get_auth_service()<br/>returns the one shared AuthService"]:::dep
        d_user["get_current_user()<br/>reads session_token cookie"]:::dep
        d_admin["get_current_admin()<br/>403 unless role is ADMIN"]:::dep
        d_user --> d_validate["AuthService.validate_session()"]
        d_admin --> d_user
    end

    subgraph AUTHR["routers/auth.py"]
        a1["POST /register<br/>limit 5/minute"] --> a1h["register()<br/>needs: get_db, get_auth_service"] --> a1s["AuthService.register()"]
        a2["POST /login<br/>limit 10/minute"] --> a2h["login()<br/>needs: get_db, get_auth_service<br/>sets the session cookie"] --> a2s["AuthService.login()"]
        a3["POST /logout"] --> a3h["logout()<br/>needs: get_db, get_auth_service<br/>deletes the cookie"] --> a3s["AuthService.logout()"]
    end

    subgraph DASHR["routers/dashboard.py"]
        b1["GET /dashboard/articles"] --> b1h["list_articles()<br/>needs: get_current_user"] --> b1s["ArticleCache.get_articles()<br/>InputSanitizer.sanitize_search_query()"]
        b2["POST /dashboard/refresh<br/>no rate limit, returns 202"] --> b2h["manual_refresh()<br/>needs: get_db, get_auth_service"] --> b2s["AuthService.validate_session()<br/>AuditLog.log_security_event()<br/>IngestionPipeline.manual_refresh()"]
    end

    subgraph ASSTR["routers/assistant.py"]
        c1["POST /assistant/summarize<br/>limit 20/minute"] --> c1h["summarize()<br/>needs: get_db, get_current_user"] --> c1s["ArticleCache.get_article_by_id()<br/>AIAssistant.summarize(query=None)"]
        c2["POST /assistant/ask<br/>limit 20/minute"] --> c2h["ask()<br/>needs: get_db, get_current_user<br/>turns SecurityConstraintException into 400"] --> c2s["ArticleCache.get_article_by_id()<br/>AIAssistant.summarize(query=question)"]
    end

    subgraph ACCTR["routers/account.py"]
        e1["GET /account/me"] --> e1h["get_profile()<br/>needs: get_current_user"] --> e1s["reads user.subscription and user.account"]
        e2["PATCH /account/preferences"] --> e2h["update_preferences()<br/>needs: get_db, get_current_user"] --> e2s["SubscriptionPreference.update_sectors()<br/>UserAccount.update_preference()"]
        e3["POST /account/change-password"] --> e3h["change_password()<br/>needs: get_db, get_current_user, get_auth_service<br/>sets a fresh cookie"] --> e3s["AuthService.change_password()"]
        e4["POST /account/change-email"] --> e4h["change_email()<br/>needs: get_db, get_current_user, get_auth_service"] --> e4s["AuthService.change_email()"]
    end

    subgraph ADMR["routers/admin.py (every route needs get_current_admin)"]
        f1["GET /admin/audit-log"] --> f1h["get_audit_log()"] --> f1s["AuditLog.get_entries()"]
        f2["GET /admin/users"] --> f2h["list_users()"] --> f2s["SELECT on User, email ILIKE filter"]
        f3["GET /admin/audit-log/export<br/>limit 5/hour"]:::nofe --> f3h["export_audit_log()"]:::nofe --> f3s["AuditLog.get_entries(), then CSV"]:::nofe
        f4["POST /admin/users/user_id/deactivate"] --> f4h["deactivate_user()"] --> f4s["AuthService.deactivate_account()"]
        f5["POST /admin/users/user_id/force-unlock"] --> f5h["force_unlock_user()"] --> f5s["AuthService.force_unlock_account()"]
    end

    subgraph MAINR["main.py"]
        g1["GET /health"] --> g1h["health()"] --> g1s["returns status and mock_mode<br/>no database check"]
    end
```

Red boxes are routes with no caller in the frontend (`api.js` has no export method). `/health` is also not called by the frontend.

---

## 9. AuthService call graph

```mermaid
flowchart LR
    classDef m fill:#eaf2ff,stroke:#2b6cb0,color:#111
    classDef s fill:#fff4d6,stroke:#b7791f,color:#111

    reg["AuthService.register()"]
    log["AuthService.login()"]
    lgo["AuthService.logout()"]
    val["AuthService.validate_session()"]
    cpw["AuthService.change_password()"]
    cem["AuthService.change_email()"]
    dea["AuthService.deactivate_account()"]
    unl["AuthService.force_unlock_account()"]

    san_e["InputSanitizer.sanitize_email()"]:::s
    san_p["InputSanitizer.sanitize_password()"]:::s
    san_s["InputSanitizer.validate_password_strength()"]:::s
    hashp["User.hash_password()<br/>bcrypt, cost from settings"]:::m
    getem["User.get_by_email()"]:::m
    verp["User.verify_password()<br/>run in a thread pool"]:::m
    incr["User.increment_failed_attempts()<br/>one atomic UPDATE ... RETURNING"]:::m
    issue["SessionToken.issue()"]:::m
    hasht["SessionToken.hash_token()"]:::m
    isexp["SessionToken.is_expired()"]:::m
    acclo["UserAccount.logout()<br/>invalidates every token of the user"]:::m
    audit["AuditLog.log_security_event()<br/>adds and flushes, caller commits"]
    sanau["InputSanitizer.sanitize_for_audit()"]:::s
    sleep["asyncio.sleep(0.35)<br/>fixed delay, unknown email, locked, deactivated"]

    reg --> san_e
    reg --> san_p
    reg --> san_s
    reg --> hashp
    reg --> getem
    reg -->|"only when the email is new"| audit

    log --> san_e
    log --> san_p
    log --> getem
    log --> sleep
    log --> verp
    log -->|"wrong password"| incr
    log -->|"right password"| issue
    log -->|"exactly one event on every branch"| audit

    lgo --> hasht
    lgo --> acclo
    lgo --> audit

    val --> hasht
    val --> isexp
    val -->|"only if audit_rejection and the token is bad"| audit

    cpw --> verp
    cpw --> san_p
    cpw --> san_s
    cpw --> hashp
    cpw --> acclo
    cpw --> issue
    cpw --> audit

    cem --> verp
    cem --> san_e
    cem --> getem
    cem --> audit

    dea --> acclo
    dea --> audit

    unl --> audit

    audit --> sanau
```

---

## 10. Scheduled job, manual refresh, digest, purge

```mermaid
flowchart TD
    classDef trig fill:#e8f5e9,stroke:#2e7d32,color:#111
    classDef fail fill:#fdecea,stroke:#c0392b,color:#111

    cron11["APScheduler cron 11:00<br/>job id daily_ingestion"]:::trig
    cron0["APScheduler cron 00:00<br/>job id midnight_purge"]:::trig
    http["POST /dashboard/refresh<br/>routers/dashboard.py manual_refresh()"]:::trig
    once["python -m app.jobs.run_once"]:::trig

    sched["scheduler.run_scheduled_ingestion()<br/>opens its own SessionLocal()"]
    purge["scheduler.run_midnight_purge()"]
    purge --> purgec["ArticleCache.purge()"]
    purge --> purgea["AuditLog CACHE_PURGED, db.commit()"]
    cron0 --> purge

    cron11 --> sched
    once --> sched
    sched -->|"scheduled=True"| run["IngestionPipeline.run_daily_pull()"]

    http --> v1["AuthService.validate_session(audit_rejection=False)"]
    v1 -->|"no session"| den["AuditLog REFRESH_DENIED, 401"]:::fail
    v1 -->|"valid"| trig["AuditLog REFRESH_TRIGGERED, db.commit()"]
    trig --> mr["IngestionPipeline.manual_refresh()"]
    mr -->|"scheduled=False"| run

    run --> g["asyncio.gather over 5 adapters x 7 sectors<br/>NewsAPIClient.fetch_articles(sector)"]
    g --> mock{"MOCK_MODE true<br/>or key empty?"}
    mock -->|"yes"| fm["_fetch_mock(): read fixtures JSON"]
    mock -->|"no"| fl["_fetch_live(): httpx GET to the provider<br/>parse_provider_datetime()"]
    fm --> raw["list of RawArticle"]
    fl --> raw
    g -->|"adapter raised"| f1["AuditLog API_FETCH_FAILED, continue"]:::fail

    raw --> norm["normalize(raw)<br/>new uuid4 id every time"]
    norm -->|"bad sector"| f2["AuditLog ARTICLE_REJECTED"]:::fail
    norm --> val["InputSanitizer.validate_article()"]
    val -->|"invalid"| f2
    val --> san["InputSanitizer.sanitize_article()"]
    san --> add["ArticleCache.add_articles()<br/>guards.enforce, wipe if the date changed, then append"]
    add --> cached["AuditLog ARTICLES_CACHED, db.commit()"]
    cached --> sc{"scheduled?"}
    sc -->|"no"| ret["return article count"]
    sc -->|"yes"| hook["dispatch_hook = EmailDigestService.dispatch_digests()"]

    hook --> gd["guards.enforce: cache fresh and non-empty<br/>otherwise SecurityConstraintException, swallowed by the pipeline"]:::fail
    hook --> subs["_get_email_subscribers(): SELECT User + SubscriptionPreference<br/>joined to UserAccount, EMAIL and ACTIVE only"]
    subs --> each["for each subscriber with sectors"]
    each --> fmt["_format_digest(): ArticleCache.get_articles(sector)<br/>render templates/digest_email.html with Jinja2"]
    fmt --> send["SendGridClient.send_email()"]
    send --> sm{"MOCK_MODE true<br/>or key empty?"}
    sm -->|"yes"| ob["_write_to_outbox(): HTML file in ./outbox"]
    sm -->|"no"| sl["_send_live(): POST to SendGrid"]
    ob --> done["AuditLog DIGEST_DISPATCHED, once after the loop, db.commit()"]
    sl --> done
```

---

## 11. AI assistant call graph

```mermaid
flowchart TD
    classDef fail fill:#fdecea,stroke:#c0392b,color:#111

    req["POST /assistant/summarize or /assistant/ask<br/>limit 20/minute each"]
    req --> cu["get_current_user()"]
    cu --> art["_get_article_or_404()<br/>ArticleCache.get_article_by_id()"]
    art -->|"not found"| nf["404"]:::fail
    art --> sum["AIAssistant.summarize(article, query, actor)<br/>/summarize passes query=None, /ask passes the question"]

    sum --> q{"query is None?"}
    q -->|"no, a question"| hash["sha256 of the query for the audit text"]
    hash --> gv["guards.enforce(InputSanitizer.validate_ai_query)<br/>regex block-list: ignore, override, system prompt, jailbreak<br/>plus empty and over-500 checks"]
    gv -->|"fails"| pia["AuditLog PROMPT_INJECTION_ATTEMPT, commit,<br/>raise SecurityConstraintException"]:::fail
    pia --> r400["router returns 400"]:::fail
    gv -->|"passes"| sq["InputSanitizer.sanitize_ai_query()"]
    sq --> scan
    q -->|"yes"| scan["InputSanitizer.article_contains_injection_pattern(article)"]
    scan -->|"match"| sus["AuditLog SUSPICIOUS_ARTICLE_CONTENT_DETECTED<br/>evidence only, does not block"]
    scan --> gem
    sus --> gem{"query is None?"}
    gem -->|"yes"| gs["GeminiClient.summarize(article, SYSTEM_PROMPT)"]
    gem -->|"no"| ga["GeminiClient.answer(article, query, SYSTEM_PROMPT)"]
    gs --> gm{"MOCK_MODE true<br/>or key empty?"}
    ga --> gm
    gm -->|"yes"| mk["_mock_summarize() or _mock_answer()"]
    gm -->|"no"| lv["_live_generate(): POST to Gemini"]
    mk --> nws
    lv --> nws{"query given AND<br/>_needs_web_search(answer)?<br/>substring match on 4 phrases"}
    nws -->|"yes"| sp["SerpAPIClient.search(query)<br/>mock snippets or live GET"]
    sp --> aug["_augment_with_search()<br/>InputSanitizer.sanitize_search_snippet() on each"]
    aug --> serp["AuditLog SERP_SEARCH_TRIGGERED"]
    serp --> done
    nws -->|"no"| done["AuditLog AI_SUMMARY_GENERATED, db.commit()"]
    done --> resp["AssistantResponse(answer)"]
```

---

## 12. Frontend to API to handler

The frontend is a React app served by Vite. It has no router library; `App.jsx` switches views with state.

```mermaid
flowchart LR
    classDef nofe fill:#fdecea,stroke:#c0392b,color:#111

    subgraph FE["frontend/src"]
        app["App.jsx<br/>checkSession(), handleLoggedOut()<br/>state: view, tab, role"]
        login["components/LoginForm.jsx<br/>handleSubmit()"]
        reg["components/RegisterForm.jsx<br/>handleSubmit()"]
        dash["components/Dashboard.jsx<br/>loadArticles(), handleSearchSubmit(),<br/>handleRefresh(), handleLogout()"]
        aip["components/AIPanel.jsx<br/>handleSummarize(), handleAsk()"]
        set["components/AccountSettings.jsx<br/>toggleSector(), handleSavePreferences(),<br/>handleChangePassword(), handleChangeEmail()"]
        adm["components/AdminPanel.jsx<br/>searchUsers(), loadAuditLog(),<br/>handleDeactivate(), handleForceUnlock()"]
        brand["components/BrandMark.jsx"]
        sect["sectors.js<br/>SECTORS list"]
    end

    subgraph APIJS["frontend/src/api.js"]
        req["request(path, options)<br/>fetch with credentials: include<br/>throws ApiError"]
        a_reg["api.register"]
        a_log["api.login"]
        a_lgo["api.logout"]
        a_art["api.getArticles"]
        a_ref["api.refresh"]
        a_sum["api.summarize"]
        a_ask["api.ask"]
        a_pro["api.getProfile"]
        a_pre["api.updatePreferences"]
        a_cpw["api.changePassword"]
        a_cem["api.changeEmail"]
        a_aud["api.getAuditLog"]
        a_usr["api.listUsers"]
        a_dea["api.deactivateUser"]
        a_unl["api.forceUnlockUser"]
    end

    subgraph BE["backend handlers"]
        h_reg["POST /register"]
        h_log["POST /login"]
        h_lgo["POST /logout"]
        h_art["GET /dashboard/articles"]
        h_ref["POST /dashboard/refresh"]
        h_sum["POST /assistant/summarize"]
        h_ask["POST /assistant/ask"]
        h_pro["GET /account/me"]
        h_pre["PATCH /account/preferences"]
        h_cpw["POST /account/change-password"]
        h_cem["POST /account/change-email"]
        h_aud["GET /admin/audit-log"]
        h_usr["GET /admin/users"]
        h_dea["POST /admin/users/id/deactivate"]
        h_unl["POST /admin/users/id/force-unlock"]
        h_exp["GET /admin/audit-log/export"]:::nofe
        h_hea["GET /health"]:::nofe
    end

    app --> login
    app --> reg
    app --> dash
    app --> set
    app --> adm
    app --> a_pro
    login --> brand
    reg --> brand
    app --> brand
    dash --> aip
    dash --> sect
    set --> sect

    login --> a_log
    reg --> a_reg
    dash --> a_art
    dash --> a_ref
    dash --> a_lgo
    aip --> a_sum
    aip --> a_ask
    set --> a_pro
    set --> a_pre
    set --> a_cpw
    set --> a_cem
    adm --> a_usr
    adm --> a_aud
    adm --> a_dea
    adm --> a_unl

    a_reg --> req
    a_log --> req
    a_lgo --> req
    a_art --> req
    a_ref --> req
    a_sum --> req
    a_ask --> req
    a_pro --> req
    a_pre --> req
    a_cpw --> req
    a_cem --> req
    a_aud --> req
    a_usr --> req
    a_dea --> req
    a_unl --> req

    a_reg --> h_reg
    a_log --> h_log
    a_lgo --> h_lgo
    a_art --> h_art
    a_ref --> h_ref
    a_sum --> h_sum
    a_ask --> h_ask
    a_pro --> h_pro
    a_pre --> h_pre
    a_cpw --> h_cpw
    a_cem --> h_cem
    a_aud --> h_aud
    a_usr --> h_usr
    a_dea --> h_dea
    a_unl --> h_unl
```

---

## 13. Which settings are read where

All settings come from `config.Settings`, loaded from environment variables or `.env`.

```mermaid
flowchart LR
    classDef set fill:#fff4d6,stroke:#b7791f,color:#111

    s_db["database_url"]:::set
    s_mock["mock_mode"]:::set
    s_tls["behind_tls_proxy"]:::set
    s_keys["newsapi_key, guardian_api_key, nytimes_api_key,<br/>gnews_api_key, mediastack_api_key"]:::set
    s_ai["gemini_api_key, serpapi_key"]:::set
    s_sg["sendgrid_api_key"]:::set
    s_from["sendgrid_from_address"]:::set
    s_bc["bcrypt_cost"]:::set
    s_lock["lockout_threshold, lockout_window_minutes"]:::set
    s_ttl["session_ttl_hours"]:::set
    s_adm["admin_email, admin_password"]:::set
    s_tz["scheduler_timezone"]:::set
    s_fo["frontend_origin"]:::set

    s_db --> u1["db/session.py (engine)<br/>alembic/env.py"]
    s_mock --> u2["adapters/news/base.py<br/>gemini_client.py, serpapi_client.py,<br/>sendgrid_client.py<br/>main.py /health"]
    s_tls --> u3["main.py (HTTPS redirect)<br/>security/headers.py (HSTS)<br/>routers/auth.py and account.py (cookie Secure flag)"]
    s_keys --> u4["each news adapter, through load_api_key()"]
    s_ai --> u5["gemini_client.py, serpapi_client.py<br/>through load_api_key()"]
    s_sg --> u6["sendgrid_client.py<br/>through load_api_key()"]
    s_from --> u7["sendgrid_client.py _send_live()"]
    s_bc --> u8["services/auth_service.py<br/>db/seed.py"]
    s_lock --> u9["services/auth_service.py login()"]
    s_ttl --> u10["services/auth_service.py<br/>routers/auth.py and account.py (cookie max_age)"]
    s_adm --> u11["db/seed.py seed_admin()"]
    s_tz --> u12["jobs/scheduler.py create_scheduler()"]
    s_fo --> u13["main.py (CORS allow_origins)"]
```
