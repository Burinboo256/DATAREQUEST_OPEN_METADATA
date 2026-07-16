.PHONY: dev test migrate seed

dev:
	docker compose up --build

test:
	cd backend && python -m pytest && ruff check app tests && mypy app
	cd frontend && npm run typecheck && npm run lint && npm test

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python -m app.seed
