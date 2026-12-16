#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec docker compose --env-file .env --env-file .env.storage -f docker-compose.broker.yml -f docker-compose.api.yml -f docker-compose.storage.yml -f docker-compose.worker.yml -f docker-compose.report.yml -f docker-compose.frontend.yml -f docker-compose.monitoring.yml "$@"
