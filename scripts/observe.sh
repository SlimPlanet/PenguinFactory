#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../deploy/observability"
if ! docker network inspect penguin-postgres-network >/dev/null 2>&1; then
  docker network create penguin-postgres-network
fi
compose() {
  if docker compose version >/dev/null 2>&1; then
    docker compose "$@"
  else
    docker-compose "$@"
  fi
}
case "${1:-minimal}" in
  minimal) compose up -d ;;
  full)
    docker network connect penguin-postgres-network penguin-postgres 2>/dev/null ||
      docker network inspect penguin-postgres-network --format '{{json .Containers}}' | grep -q penguin-postgres
    if ! docker exec penguin-postgres psql -U penguin -d penguin -Atc "select 1 from pg_database where datname='mlflow'" | grep -qx 1; then
      docker exec penguin-postgres createdb -U penguin mlflow
    fi
    compose -f compose.yaml -f full.yaml --profile full up -d
    ;;
  down) compose -f compose.yaml -f full.yaml --profile full down ;;
  *) printf 'Use minimal, full, or down.\n' >&2; exit 2 ;;
esac
