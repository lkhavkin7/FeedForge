FROM python:3.11-slim

WORKDIR /app

# psycopg[binary] avoids needing libpq-dev; keep the image lean otherwise.
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./alembic.ini
COPY fixtures ./fixtures

RUN pip install --no-cache-dir ".[dev]"

# Section 8 hardening: don't run the app as root.
RUN mkdir -p /app/outbox \
    && useradd --create-home --uid 1000 feedforge \
    && chown -R feedforge:feedforge /app

USER feedforge

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
