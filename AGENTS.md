# Repository Guidelines

## Project Structure & Module Organization

SiDataReq is a small monorepo:

- `frontend/` contains the React 19, TypeScript, and Vite SPA. Shared UI belongs in `src/components/`; feature logic belongs in `src/features/`.
- `backend/` contains FastAPI, SQLAlchemy models, Alembic migrations, seed logic, and pytest tests.
- `docs/` holds architecture and OpenMetadata verification records. Keep the workflow reference under `docs/assets/`.
- `nginx/` and `docker-compose.yml` define local routing and services. OpenMetadata is external and must never be added to Compose.

## Build, Test, and Development Commands

- `docker compose up --build` starts frontend, backend, PostgreSQL, and Nginx at `http://localhost:8080`.
- `cd backend && .venv\Scripts\alembic upgrade head` applies database migrations.
- `cd backend && .venv\Scripts\python -m app.seed` loads idempotent synthetic data.
- `cd backend && .venv\Scripts\python -m pytest -W error` runs backend tests.
- `cd backend && .venv\Scripts\ruff check app tests && .venv\Scripts\mypy app` runs backend static checks.
- `cd frontend && npm.cmd run typecheck && npm.cmd run lint && npm.cmd test && npm.cmd run build` verifies the SPA.

## Coding Style & Naming Conventions

Use 4-space Python indentation and 2-space TypeScript indentation. Python modules and functions use `snake_case`; React components and classes use `PascalCase`; variables use `camelCase`. Keep API schemas typed and routes thin. Use existing shadcn-style primitives and Lucide icons. The default UI language is Thai.

## Testing Guidelines

Name backend tests `test_*.py` and frontend tests `*.test.tsx`. Add regression tests for defects. Test backend authorization and integration boundaries; frontend permission hiding is not authoritative. Run migrations against PostgreSQL when models change.

## Commit & Pull Request Guidelines

Use short imperative commits, for example `Add OpenMetadata health check`. Pull requests must include scope, test results, linked issues, migration notes, and screenshots for UI changes.

## Security & Interaction Logs

OpenMetadata credentials are backend-only. Never place them in Vite variables, browser storage, responses, logs, or commits. Append each prompt and response summary to `logs/chat/YYYY-MM-DD.md`; place large sanitized outputs in `logs/output/`. Never overwrite prior entries or record secrets or personal data.
