.PHONY: up down logs migrate test check fmt gen-api ingest embed extract eval eval-report seed e2e

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	cd backend && uv run alembic upgrade head

ingest:
	cd backend && uv run python -m app.cli ingest

embed:
	cd backend && uv run python -m app.cli embed

extract:
	cd backend && uv run python -m app.cli extract

eval:
	cd backend && uv run python -m app.cli eval all

eval-report:
	cd backend && uv run python -m app.evals.report

test:
	cd backend && uv run pytest
	cd frontend && npm run test

check:
	cd backend && uv run ruff check app tests
	cd backend && uv run ruff format --check app tests
	cd backend && uv run mypy --strict app
	cd backend && uv run mypy --explicit-package-bases tests
	cd backend && uv run pytest
	cd frontend && npm run lint
	cd frontend && npx tsc --noEmit
	cd frontend && npm run test

fmt:
	cd backend && uv run ruff check --fix app
	cd backend && uv run ruff format app
	cd frontend && npx prettier --write "src/**/*.{ts,tsx,css,html}"

gen-api:
	cd backend && uv run python -c "import json; from app.main import app; open('openapi.json', 'w').write(json.dumps(app.openapi()))"
	cd frontend && npm run gen:api

seed:
	cd backend && uv run python -m app.cli seed --fixture e2e

e2e:
	docker compose -f docker-compose.e2e.yml up -d --build
	cd backend && uv run alembic upgrade head
	cd backend && uv run python -m app.cli seed --fixture e2e
	timeout 120 bash -c 'until curl -sf http://localhost:8000/api/health >/dev/null && curl -sf http://localhost:5173 >/dev/null; do sleep 2; done' || (docker compose -f docker-compose.e2e.yml logs --tail=40; docker compose -f docker-compose.e2e.yml down; exit 1)
	(cd frontend && npx playwright test); status=$$?; docker compose -f docker-compose.e2e.yml down; exit $$status
