.PHONY: up down api web migrate test lint
up:        ; docker compose up -d --wait
down:      ; docker compose down
migrate:   ; cd apps/api && alembic upgrade head
api:       ; cd apps/api && uvicorn app.main:app --reload --port 8000
web:       ; cd apps/web && npm run dev
test:      ; cd apps/api && pytest -q && cd ../web && npm test
lint:      ; cd apps/api && ruff check . && ruff format --check . && cd ../web && npm run typecheck && npm run lint
