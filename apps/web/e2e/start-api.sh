#!/usr/bin/env bash
# Starts a throw-away API for the browser tests: fresh database `civic_e2e` (Postgres + Redis must be running).
set -euo pipefail
cd "$(dirname "$0")/../../api"
PG=${E2E_PG_URL:-postgresql://postgres@localhost:5433}
psql "$PG/postgres" -qc "drop database if exists civic_e2e" -c "create database civic_e2e"
psql "$PG/civic_e2e" -qc "create extension if not exists postgis"
export CIVIC_ENV=test
export CIVIC_DATABASE_URL="${PG/postgresql:/postgresql+asyncpg:}/civic_e2e"
export CIVIC_CORS_ORIGINS='["http://localhost:3100"]'
export CIVIC_REDIS_URL="${CIVIC_REDIS_URL:-redis://localhost:6379/9}"
exec python3 -m scripts.e2e_server
