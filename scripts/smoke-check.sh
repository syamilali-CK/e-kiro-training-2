#!/usr/bin/env bash
# Starts the database, waits until healthy, prints OK or FAIL per check.
set -u
cd "$(dirname "$0")/.."

fail=0
ok()   { echo "OK    $1"; }
bad()  { echo "FAIL  $1"; fail=1; }

if [ ! -f .env ]; then
  cp .env.example .env
  echo "INFO  .env was missing; created it from .env.example"
fi

if docker compose up -d db >/dev/null 2>&1; then ok "docker compose up -d db"; else bad "docker compose up -d db"; echo "FAIL  PostgreSQL is not healthy"; exit 1; fi

cid=$(docker compose ps -q db)
status=""
for _ in $(seq 1 30); do
  status=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null)
  [ "$status" = "healthy" ] && break
  sleep 2
done
if [ "$status" = "healthy" ]; then ok "container healthcheck is healthy"; else bad "container healthcheck (status: ${status:-unknown})"; fi

# Credentials come from the container's own environment, not from this script.
if docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select 1"' 2>/dev/null | grep -q '^1$'; then
  ok "can run a query"
else
  bad "can run a query"
fi

if docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "show server_version"' 2>/dev/null | grep -q '^16'; then
  ok "server is PostgreSQL 16"
else
  bad "server is PostgreSQL 16"
fi

if [ "$fail" -eq 0 ]; then echo "PostgreSQL is healthy"; else echo "FAIL  PostgreSQL is not healthy"; fi
exit "$fail"
