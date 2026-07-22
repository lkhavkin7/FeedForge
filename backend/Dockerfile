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

RUN mkdir -p /app/outbox

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
