#!/bin/sh
set -e
cd "$(dirname "$0")/.."
git pull
docker compose --profile test build
docker compose --profile test run --rm tests
docker compose up -d
docker compose ps