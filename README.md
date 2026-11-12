# FeedForge

A full-stack news aggregation and AI assistant app. It pulls articles from five news APIs, organizes them into sector dashboards, answers questions about the news with an AI assistant, and emails a daily digest. It started as a UML/OCL security-modeling course project and was built out into a working FastAPI + React + PostgreSQL application, with security requirements traced from the model into the code.

> **Status:** runs locally with Docker Compose. By default it runs in **mock mode**: news comes from bundled sample fixtures, and the AI assistant and email digest are stubbed, so no API keys are needed. Real integrations are a per-key switch in `.env`. A production rebuild (cloud deployment, background ingestion workers, RAG over stored articles, CI/CD) is planned next.

## Features

- **Sector news dashboard** fed by five news sources (NewsAPI, The Guardian, NYTimes, GNews, Mediastack), each behind its own adapter. A missing key degrades that one source instead of breaking the app.
- **AI assistant** (Gemini, with SerpAPI web search) that answers questions about the current news.
- **Daily email digest** (SendGrid), sent as part of the daily ingestion run.
- **Scheduled jobs** (APScheduler): a daily ingestion run and a midnight purge.
- **Admin tools**: user lookup and an audit log.

## Security

Designed from a STRIDE threat model and use-case/misuse-case diagrams (see `docs/`):

- Session-cookie authentication with bcrypt password hashing
- Account lockout after repeated failed logins, applied with an atomic counter so concurrent requests can't race past the limit
- Per-IP rate limiting on login and registration
- Audit logging of security-relevant events
- Input sanitization and protective response headers
- Defenses for AI-specific threats found in threat modeling: indirect prompt injection, unsanitized search snippets, and missing AI rate limiting, each with dedicated tests

## Architecture

```
Browser (React + Vite)
        │  HTTP, session cookie
        ▼
FastAPI backend ── middleware: CORS, security headers, rate limiter
        │
        ├── routers (auth, dashboard, assistant, account, admin)
        │        │
        │        ▼
        │    services (auth, ingestion pipeline, AI assistant, email digest, audit log)
        │        │                         │
        │        ▼                         ▼
        │    PostgreSQL               adapters ── news APIs, Gemini, SerpAPI, SendGrid
        │   (SQLAlchemy + Alembic)         (or local fixtures in mock mode)
        │
        └── scheduler (APScheduler): daily ingestion, midnight purge
```

## Tech stack

**Backend:** Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, APScheduler, slowapi, bcrypt, httpx
**Frontend:** React, Vite
**Infrastructure:** Docker Compose (db, backend, frontend)
**Testing:** pytest (unit, integration, regression, and OCL-constraint tests)

## Run it locally

Requires Docker.

```bash
git clone https://github.com/lkhavkin7/FeedForge.git
cd FeedForge
cp .env.example .env        # defaults run in mock mode, no keys needed
docker compose up --build
```

- Frontend: http://localhost:5173
- API: http://localhost:8000 (health check at `/health`)
- A development admin account is seeded from `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `.env`. Change these before using real data.

On startup the backend applies database migrations (`alembic upgrade head`), seeds the admin user, then starts the API.

To use real integrations, set `MOCK_MODE=false` and fill in the API keys in `.env`.

## Tests

```bash
docker compose exec backend pytest
docker compose exec backend pytest -m regression   # critical user flows only
```

## Project docs

- `FEEDFORGE_BUILD_SPEC.md`: the build specification, with requirement and constraint IDs referenced throughout the code
- `docs/TEST_PLAN.md` and `docs/PENTEST_PLAN.md`: testing and penetration-testing plans
- `docs/FeedForge_UseCase_MisuseCase_Diagram.md` and `docs/deliverables/`: the original security-modeling material (see the provenance note in `docs/README.md`)

## Author

**Leo Khavkin**: [GitHub](https://github.com/lkhavkin7) · [LinkedIn](https://www.linkedin.com/in/leo-khavkin-ml-ai)
