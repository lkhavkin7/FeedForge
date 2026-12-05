#!/bin/sh
set -e
cd "$(dirname "$0")/.."
git pull
sudo docker compose --profile test build
sudo docker compose --profile test run --rm tests
sudo docker compose up -d
sudo docker compose ps