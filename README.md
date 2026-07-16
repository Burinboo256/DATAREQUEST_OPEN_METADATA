# SiDataReq

SiDataReq is a Thai-first data access request portal. React communicates only with FastAPI. PostgreSQL stores request workflow transactions, while the existing external OpenMetadata server remains the source of catalog and governance metadata.

## Implemented Scope

Phase 1 provides the project foundation, authentication, RBAC, database, health checks, and local containers. Phase 2 adds backend-only catalog discovery and request creation. Phase 3 adds explainable risk assessment, sequential approvals, audit history, and notifications. Phase 4 adds provisioning, delivery, issue resolution, local metadata change proposals, and governance metrics. Phase 5 completes the verified read-only OpenMetadata boundary. Phase 6 adds production hardening and operational readiness. Phase 7 adds local registration, email verification, password login, password recovery, and administration through backend-only services. Phase 8 adds versioned Risk Rule Management and Workflow & Approval Policy with simulation, controlled publishing, rollback, and immutable request policy snapshots.

See [`docs/tech-stack-and-phase-architecture.md`](docs/tech-stack-and-phase-architecture.md) for the implemented technology stack and Mermaid diagrams for every phase.

See [`docs/post-phase8-development-roadmap.md`](docs/post-phase8-development-roadmap.md) for the evidence-based Phase 9-13 roadmap and production prerequisites.

See [`docs/phase9-production-readiness.md`](docs/phase9-production-readiness.md) for implemented Phase 9 controls, live certification commands, external dependencies, and acceptance sign-off status.

For formal Phase 9 closure, copy
[`ops/phase9/acceptance-record.example.json`](ops/phase9/acceptance-record.example.json),
fill it with sanitized organization evidence, and run
`python scripts/phase9_acceptance_gate.py <acceptance-record.json>`. The gate requires
all owners/environments, release certification, browser smoke, drills, and four-role
sign-off; the example intentionally fails until those external activities are complete.

## Workflow APIs

```text
GET  /api/catalog/capabilities
GET  /api/catalog/search
GET  /api/catalog/entities/{entity_type}/{entity_id}
GET  /api/catalog/entities/{entity_type}/{entity_id}/lineage
GET  /api/catalog/entities/{entity_type}/{entity_id}/quality
GET  /api/catalog/lookups/{lookup_type}
GET  /api/requests
POST /api/requests
GET  /api/requests/{request_id}
PATCH /api/requests/{request_id}
POST /api/requests/{request_id}/submit
POST /api/requests/{request_id}/resubmit
POST /api/requests/{request_id}/cancel
GET  /api/requests/{request_id}/risk
GET  /api/approvals
GET  /api/approvals/{approval_id}
POST /api/approvals/{approval_id}/approve
POST /api/approvals/{approval_id}/reject
POST /api/approvals/{approval_id}/request-information
POST /api/approvals/{approval_id}/reassign
GET  /api/audit
GET  /api/audit/export
GET  /api/notifications
POST /api/notifications/{notification_id}/read
GET  /api/provisioning
GET  /api/provisioning/{task_id}
PATCH /api/provisioning/{task_id}
POST /api/provisioning/{task_id}/complete
POST /api/provisioning/{task_id}/deliver
POST /api/requests/{request_id}/confirm-receipt
GET  /api/issues
POST /api/issues
GET  /api/issues/{issue_id}
PATCH /api/issues/{issue_id}
POST /api/issues/{issue_id}/resolve
POST /api/issues/{issue_id}/metadata-proposals
GET  /api/issues/assignees
POST /api/issues/{issue_id}/attachments
GET  /api/issues/{issue_id}/attachments
GET  /api/attachments/{attachment_id}/download
GET  /api/metadata-proposals
GET  /api/dashboard/metrics
GET  /api/admin/config
GET  /api/admin/users
PUT  /api/admin/users/{user_id}/roles
GET  /api/admin/policies
POST /api/admin/policies
GET  /api/admin/policies/{policy_id}
PUT  /api/admin/policies/{policy_id}
POST /api/admin/policies/{policy_id}/simulate
POST /api/admin/policies/{policy_id}/publish
POST /api/admin/policies/{policy_id}/rollback
```

Catalog responses are normalized by FastAPI. The React application never receives the OpenMetadata base URL, credentials, authorization headers, or raw upstream payloads. Draft updates require the current version and return HTTP 409 for stale autosaves. Workflow mutations use optimistic version checks, optional `Idempotency-Key`, immutable audit events, and backend RBAC. Risk rules recommend a level and route; they never approve a request automatically.

Catalog reads support tables, dashboards, schemas, pipelines, topics, ML models, API collections, and API endpoints. Exact filters use the verified OpenMetadata `fieldQuery` resource and require an entity type. Lookup results expose only normalized IDs and names; upstream user email and administrator fields are discarded. Quality result diagnostics are returned only to users with governance permission. Missing upstream capabilities degrade to explicit unavailable states.

Final approval creates one idempotent provisioning task. The first release records delivery work through `MockProvisioningAdapter`; it does not execute database grants or expose delivery secrets. Metadata corrections are stored as `PROPOSED` records in PostgreSQL and never write to OpenMetadata.

Issue attachments allow PDF, PNG, JPEG, CSV, and text files up to 5 MB by default. Content stays in the backend-only `attachment_data` volume; API responses expose neither content nor storage keys. Downloads require both an authenticated authorized session and a short-lived HMAC-signed URL. `PlaceholderMalwareScanner` is an adapter boundary and must be replaced with the organization's scanner before production.

## Prerequisites

- Node.js 22+
- Python 3.11+ (Docker uses 3.12)
- PostgreSQL 15+ or Docker Desktop

## Docker Setup

```powershell
Copy-Item .env.example .env
docker compose config
docker compose up --build
```

Open `http://localhost:8080`. FastAPI documentation is available at `http://localhost:8000/docs`. Compose starts frontend, backend, PostgreSQL, and Nginx. Redis is optional with `docker compose --profile cache up --build`. It never starts OpenMetadata.

The product name is `SiDataReq`. Existing technical identifiers such as the `autogov` Docker project, database/user, package names, cookie names, seed command, and local mock email domain are retained for backward compatibility with deployed volumes, sessions, scripts, and identity-provider configuration.

Set the existing server URL and token only in `.env`. Keep `OPENMETADATA_MOCK_MODE=false` for integration environments. Use `true` only for tests or offline development. Check the connection through `GET /api/health/openmetadata`; live verification instructions and results belong in `docs/openmetadata-integration.md`.

## Authentication and Roles

Development defaults to mock authentication. For an organization identity provider, register `http://localhost:8080/api/auth/oidc/callback`, then set `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, and `OIDC_ROLE_MAPPING_JSON` in `.env`. Set `MOCK_AUTH_ENABLED=false`, `AUTH_COOKIE_SECURE=true`, and use HTTPS in production. See `docs/authentication.md` for claim mapping and session behavior.

Local email/password authentication is opt-in. Set `LOCAL_AUTH_ENABLED=true`, define `LOCAL_AUTH_ALLOWED_DOMAINS`, and configure the backend-only `SMTP_*` variables. New verified accounts receive the `REQUESTER` role. Apply the latest migration before enabling it. Gmail and Workspace setup, token lifetime, and recovery behavior are documented in `docs/local-authentication.md`.

The browser receives only an opaque HTTP-only session cookie. OIDC tokens and client credentials remain in the FastAPI process and are never returned by the API. Users with multiple assigned roles select one active role; backend permission checks always use that active role.

## Admin Console

Open `http://localhost:8080/admin/settings` with an active `ADMIN` role. The console provides:

- a redacted view of authentication, SMTP, OpenMetadata, CORS, upload, and security settings;
- searchable user and account-status management;
- assignment of one or more global roles, including `REQUESTER`, `DATA_OWNER`, `DATA_STEWARD`, `IT_PROVISIONER`, `SECURITY_REVIEWER`, `AUDITOR`, and `ADMIN`.

For local development, sign in with the seeded mock administrator and grant `ADMIN` to a verified local account. Production administrators must be bootstrapped through trusted OIDC role mapping or a controlled database migration; never enable mock authentication for this purpose.

Role updates take effect for active sessions immediately and create immutable audit events. The backend prevents self-demotion and removal of the final active administrator. Runtime settings are intentionally read-only because they come from environment variables and deployment secrets. Update those values outside the browser, then recreate the backend container with `docker compose up -d --force-recreate backend`. See `docs/admin-console.md` for the complete authorization and safety model.

Open `http://localhost:8080/admin/policies` to manage Phase 8 risk and approval policies. Create a draft from any version, edit structured conditions, save, simulate against an existing request ID, then publish. Only one version can be active; publishing retires the previous version, while rollback publishes a new copy of the selected retired version. Published content is immutable. See `docs/policy-management.md` and the detailed [`docs/policy-management-technical-flow.md`](docs/policy-management-technical-flow.md).

## Local Development

Backend:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
$env:DATABASE_URL="postgresql+psycopg://autogov:autogov@localhost:5432/autogov"
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.seed
.venv\Scripts\uvicorn app.main:app --reload
```

Frontend:

```powershell
cd frontend
npm.cmd install
$env:VITE_API_BASE_URL="http://localhost:8000/api"
npm.cmd run dev
```

## Checks

```powershell
cd backend
.venv\Scripts\python -m pytest
.venv\Scripts\ruff check app tests
.venv\Scripts\mypy app

cd ..\frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

Seed content is synthetic and contains no real patient, employee, or customer records. Mock authentication is enabled only in development/test and must be replaced by OIDC or configured local authentication before production.

## Production Deployment

Production uses `docker-compose.production.yml`, builds the React SPA as static assets, disables mock auth and API documentation, and requires verified HTTPS integrations. It accepts OIDC, configured local authentication, or both. It does not seed data and does not deploy OpenMetadata. See `docs/production-deployment.md` and `docs/security-checklist.md` before rollout.

For complete Thai VM installation, TLS, firewall, secrets, deployment, backup, upgrade, rollback, and acceptance procedures, see the [Ubuntu/Linux guide](PRODUCTION_VM_SETUP_TH.md) and [Windows guide](PRODUCTION_VM_SETUP_WINDOWS_TH.md).
