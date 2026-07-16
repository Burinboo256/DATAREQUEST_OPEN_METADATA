# SiDataReq — Vibe Coding Master Prompt (Existing OpenMetadata Server)

> **Purpose:** Use this file as the primary implementation prompt for Cursor, Claude Code, GitHub Copilot, Windsurf, Cline, Roo Code, or another coding agent.
>
> **Reference workflow image:** `docs/assets/autogov-workflow-reference.png`

---

## How to use this prompt

1. Place this file in the root of the repository.
2. Place the workflow reference image at:
   `docs/assets/autogov-workflow-reference.png`
3. Ask the coding agent:

```text
Read AUTOGOV_VIBE_CODING_PROMPT.md and implement the project phase by phase.
An existing OpenMetadata server is already available and must be used.
Do not deploy or add another OpenMetadata instance.
Start with Phase 1 only.
Before writing code, present the architecture decisions, folder structure,
database model, workflow transition matrix, RBAC matrix, OpenMetadata connection
verification plan, and implementation plan.
Do not continue to the next phase until type checking, linting, tests, and the
current phase acceptance criteria pass.
```

---

# Master Prompt

You are a senior full-stack architect, React engineer, UX designer, data governance specialist, security engineer, and OpenMetadata integration engineer.

Build a production-ready responsive web application named:

**SiDataReq — ระบบร้องขอและกำกับดูแลการใช้ข้อมูล**

The application is an enterprise Data Access Request Portal integrated with OpenMetadata as the central metadata catalog and governance backend.

The default user interface language must be Thai. The architecture must support English localization later.

Do not generate the entire system in one large file. Use modular components, strict typing, clear naming, testable services, and incremental delivery.

---

## 1. Business objective

Create a web application that allows organizational users to:

1. Search and discover organizational data.
2. Review metadata before submitting a request.
3. Submit a data access request with a clear business purpose.
4. Route the request to the correct Data Owner, Data Steward, or reviewer.
5. Allow approvers to approve, reject, or request more information.
6. Route approved requests to IT or the Data Provisioning team.
7. Track preparation and delivery of requested data.
8. Allow users to report data-quality, metadata, access, or usage problems.
9. Allow Data Stewards to monitor requests, feedback, metadata, and quality.
10. Establish an organizational data standard through OpenMetadata domains, owners, glossary terms, classifications, lineage, and data-quality information.

The application must follow these governance principles:

- Fast and accurate data discovery.
- Data quality must be reviewed before use.
- Users must have a clear feedback channel.
- Data access must be controlled systematically.
- Every action must be auditable.
- Metadata and business definitions must be standardized.
- Access must follow least privilege and purpose limitation.
- Sensitive and personal data require additional review.
- The application manages requests and metadata, not the actual business dataset.

---

## 2. Reference workflow

Follow the logic shown in:

`docs/assets/autogov-workflow-reference.png`

Main business flow:

```text
ต้องการข้อมูล
→ ค้นหาและร้องขอข้อมูลที่ต้องการ
→ อนุมัติการใช้ข้อมูล
→ เตรียมข้อมูลและนำส่งข้อมูลส่วนบุคคล (ถ้ามี)
→ ได้รับแจ้งว่าได้ข้อมูล
→ นำข้อมูลไปวิเคราะห์
```

Alternative branches:

```text
ไม่อนุมัติ
→ แจ้งผู้ร้องและผู้ปิดการพิจารณาคำขอข้อมูล
```

```text
พบปัญหา
→ แจ้งปัญหาข้อมูลที่พบ
→ รับทราบปัญหา ติดตาม และแก้ไขโดย Data Owner
→ ผู้ร้องได้รับการแจ้งผล
```

Governance outcomes:

1. เข้าถึงข้อมูลได้รวดเร็วและแม่นยำ
2. ตรวจสอบคุณภาพข้อมูลก่อนใช้งาน พร้อมช่องทางส่ง Feedback
3. ควบคุมการใช้งานข้อมูลอย่างมีระบบ
4. สร้างมาตรฐานข้อมูลกลางทั้งองค์กร

---

## 3. Workflow state machine

Implement the following workflow as a validated state machine.

### Main states

```text
DRAFT
→ SUBMITTED
→ UNDER_REVIEW
→ APPROVED
→ PROVISIONING
→ READY_FOR_DELIVERY
→ DELIVERED
→ IN_USE
→ CLOSED
```

### Alternative states

```text
SUBMITTED → NEED_MORE_INFORMATION
NEED_MORE_INFORMATION → RESUBMITTED
RESUBMITTED → UNDER_REVIEW

UNDER_REVIEW → REJECTED

PROVISIONING → PROVISIONING_BLOCKED
PROVISIONING_BLOCKED → PROVISIONING

DELIVERED → ISSUE_REPORTED
IN_USE → ISSUE_REPORTED

ISSUE_REPORTED → INVESTIGATING
INVESTIGATING → RESOLVED
RESOLVED → IN_USE
RESOLVED → CLOSED
```

A request may also become:

```text
CANCELLED
EXPIRED
```

Every transition must:

- Be validated on the backend.
- Check the actor's role and ownership scope.
- Validate required comments or conditions.
- Record the previous and next state.
- Create an immutable audit event.
- Generate notifications where required.
- Support idempotency.
- Prevent stale updates through optimistic concurrency.

---

## 4. Required architecture

Use this architecture:

```text
React Web Application
        |
        | HTTPS / REST API
        v
Application Backend
- Authentication
- Authorization and RBAC
- Workflow engine
- Approval routing
- Risk engine
- Audit logging
- Notification orchestration
        |
        +-------------------------+
        |                         |
        v                         v
PostgreSQL                 OpenMetadata REST API
Transactional data         Metadata and governance data
```

### Source of truth

**PostgreSQL is the source of truth for:**

- Data access requests
- Requested asset snapshots
- Approval decisions
- Provisioning tasks
- Comments
- Attachments
- Data issues
- Notifications
- Workflow rules
- Risk rules
- SLA policies
- Audit events

**OpenMetadata is the source of truth for:**

- Data assets
- Descriptions
- Owners
- Teams
- Domains
- Data products
- Glossary terms
- Classification tags
- Tier and certification
- Schema and column metadata
- Lineage
- Data quality metadata
- Test cases and test results

Do not use OpenMetadata custom properties as the only storage for request workflow transactions.

---

## 5. Technology stack

### Frontend

- React 19
- TypeScript
- Vite
- React Router
- Tailwind CSS
- shadcn/ui
- React Hook Form
- Zod
- TanStack Query
- TanStack Table
- Lucide React
- Recharts
- i18next
- date-fns
- Vitest
- React Testing Library
- MSW for mocked API responses
- Playwright for end-to-end tests

The frontend must be a Single Page Application.

Do not use:

- Next.js
- Server Components
- Server Actions
- Next.js Route Handlers

### Backend

Preferred stack:

- FastAPI
- Python 3.12+
- Pydantic
- SQLAlchemy 2
- Alembic
- PostgreSQL
- httpx
- structlog or standard structured logging
- pytest
- pytest-asyncio

Alternative backend stack is NestJS only when explicitly requested.

### Infrastructure

- Docker
- Docker Compose
- Nginx
- `.env` configuration
- Optional Redis adapter for rate limits, caching, or background jobs
- OpenMetadata is an existing external service and must not be deployed by this repository

---

## 6. Security boundaries

The React frontend must never call OpenMetadata directly.

All OpenMetadata requests must follow:

```text
React Frontend
→ Application Backend API
→ OpenMetadata REST API
```

The OpenMetadata API token must exist only in backend environment variables.

Never expose the token through:

- React source code
- Browser storage
- Vite variables
- API responses
- Error messages
- Client logs
- Source maps

`VITE_API_BASE_URL` may contain only the Application Backend URL.

Never use a variable such as:

```text
VITE_OPENMETADATA_TOKEN
```

Store authentication tokens in secure, HTTP-only cookies where applicable.

Real OpenMetadata credentials must be supplied only through uncommitted backend environment variables or a deployment secret manager.

---

## 7. Repository structure

Create the repository using the following structure:

```text
autogov/
├── AUTOGOV_VIBE_CODING_PROMPT.md
├── README.md
├── docs/
│   ├── architecture.md
│   ├── api.md
│   ├── security-checklist.md
│   ├── openmetadata-integration.md
│   ├── workflow.md
│   └── assets/
│       └── autogov-workflow-reference.png
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/
│   │   │   ├── router.tsx
│   │   │   ├── providers.tsx
│   │   │   └── query-client.ts
│   │   ├── assets/
│   │   ├── components/
│   │   │   ├── ui/
│   │   │   ├── layout/
│   │   │   ├── workflow/
│   │   │   ├── catalog/
│   │   │   ├── requests/
│   │   │   ├── approvals/
│   │   │   ├── provisioning/
│   │   │   ├── issues/
│   │   │   └── charts/
│   │   ├── features/
│   │   │   ├── auth/
│   │   │   ├── dashboard/
│   │   │   ├── catalog/
│   │   │   ├── requests/
│   │   │   ├── approvals/
│   │   │   ├── provisioning/
│   │   │   ├── issues/
│   │   │   ├── governance/
│   │   │   ├── notifications/
│   │   │   └── admin/
│   │   ├── hooks/
│   │   ├── i18n/
│   │   ├── lib/
│   │   │   ├── api-client.ts
│   │   │   ├── auth.ts
│   │   │   ├── permissions.ts
│   │   │   ├── formatters.ts
│   │   │   └── constants.ts
│   │   ├── pages/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── stores/
│   │   ├── types/
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── tests/
│   ├── e2e/
│   ├── index.html
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies/
│   │   │   └── routes/
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   ├── logging.py
│   │   │   └── exceptions.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   │   ├── workflow/
│   │   │   ├── risk/
│   │   │   ├── approval/
│   │   │   ├── provisioning/
│   │   │   ├── notification/
│   │   │   └── openmetadata/
│   │   ├── adapters/
│   │   ├── middleware/
│   │   ├── database/
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── nginx/
│   └── nginx.conf
├── scripts/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── Makefile
```

---

## 8. Existing OpenMetadata environment

An OpenMetadata server already exists and must be used as the primary metadata backend.

Do not:

- Deploy a new OpenMetadata instance.
- Add OpenMetadata as a Docker Compose service.
- Upgrade, reconfigure, migrate, restart, or delete the existing OpenMetadata server from this repository.
- Assume the OpenMetadata version or API behavior.
- Put real server credentials in Markdown, source code, committed `.env` files, or frontend variables.

OpenMetadata is external infrastructure.

Before implementing the catalog integration:

1. Read connection settings from backend-only environment variables.
2. Verify server availability.
3. Verify SSL behavior.
4. Verify authentication.
5. Detect or confirm the installed OpenMetadata version.
6. Inspect supported REST API capabilities for that version.
7. Test pagination.
8. Confirm fields returned for owners, teams, domains, data products, tags, glossary terms, lineage, schema, columns, data profiles, test cases, and test results.
9. Document confirmed endpoints and version-specific behavior in `docs/openmetadata-integration.md`.
10. Implement only against verified capabilities.

Use capability detection and graceful fallback behavior.

When an OpenMetadata capability is unavailable:

- Do not break the full page.
- Display `ข้อมูลนี้ไม่พร้อมใช้งาน`.
- Log a sanitized backend warning.
- Never expose tokens, headers, stack traces, or upstream-sensitive details.

Mock mode must remain available only for:

- Automated tests
- Offline frontend development
- Local development when the existing server is unavailable

The production/default integration mode is the existing OpenMetadata server.

---

## 9. OpenMetadata integration

Create a server-side OpenMetadata integration layer.

### Environment variables

```env
OPENMETADATA_BASE_URL=https://openmetadata.example.org
OPENMETADATA_API_TOKEN=
OPENMETADATA_API_VERSION=
OPENMETADATA_VERIFY_SSL=true
OPENMETADATA_MOCK_MODE=false
OPENMETADATA_TIMEOUT_SECONDS=15
OPENMETADATA_CACHE_TTL_SECONDS=60
```

### Required OpenMetadata capabilities

Support discovery and reading across applicable entity types such as:

- Tables
- Dashboards
- Pipelines
- Topics
- Database schemas
- ML models
- API collections
- API endpoints

Search filters:

- Keyword
- Asset type
- Service
- Database
- Schema
- Domain
- Data product
- Owner
- Team
- Classification
- Glossary term
- Tier
- Certification
- Sensitive-data status

For each asset, display:

- Name
- Display name
- Fully qualified name
- Entity type
- Description
- Owner
- Team
- Domain
- Data product
- Service
- Database
- Schema
- Tags
- Classifications
- Glossary terms
- Tier
- Certification
- Usage information when available
- Last metadata update
- OpenMetadata URL
- Upstream lineage
- Downstream lineage
- Column definitions
- Column-level tags
- Profile summary when authorized
- Data-quality test summary
- Recent failed tests
- Metadata completeness warnings

### OpenMetadata client

Create an `OpenMetadataClient` with methods such as:

```text
search_assets(filters)
get_entity_by_id(entity_type, entity_id, fields)
get_entity_by_fqn(entity_type, fqn, fields)
get_lineage(entity_type, entity_id, upstream_depth, downstream_depth)
get_glossary_terms(query)
get_domains()
get_teams()
get_users()
get_data_quality_summary(entity)
get_test_case_results(entity)
update_entity_description(entity_type, entity_id, description)
update_entity_owner(entity_type, entity_id, owner)
update_entity_tags(entity_type, entity_id, tags)
update_entity_glossary_terms(entity_type, entity_id, terms)
```

Responsibilities:

- Add authorization headers server-side.
- Normalize the base URL.
- Detect or validate the OpenMetadata version.
- Use only endpoints documented for the configured version.
- Apply timeout and retry policies.
- Support pagination.
- Handle 401, 403, 404, 409, 429, and 5xx errors.
- Map upstream errors to sanitized application errors.
- Record request duration.
- Never log tokens.
- Cache suitable read-only metadata briefly.
- Avoid caching permission-sensitive responses too long.
- Add unit tests with mocked OpenMetadata responses.

Do not invent undocumented endpoints.

---

## 10. Mock mode

The application must support offline development and automated testing without connecting to the existing OpenMetadata instance.

Use:

```env
OPENMETADATA_MOCK_MODE=true
```

Create realistic mock assets such as:

- Patient Encounter Table
- Laboratory Result Table
- Medication Order Table
- Patient Demographic Table
- Hospital Executive Dashboard
- Antibiotic Usage Dashboard
- Appointment Table
- Billing Summary Table
- Clinical Department Dimension
- Drug Master Table

Include examples of:

- PII tags
- Sensitive tags
- Confidential tags
- Restricted tags
- Domain ownership
- Glossary terms
- Passed quality tests
- Failed quality tests
- Missing owner
- Missing description
- Upstream lineage
- Downstream lineage

Create mock users for every role.

Display a development role switcher only when mock mode is enabled.

Use an API abstraction layer so React components do not change when switching from mocked APIs to the real backend.

---

## 11. Roles and permissions

Implement server-side RBAC.

### REQUESTER

- Search the catalog.
- View permitted metadata.
- Create and edit drafts.
- Submit requests.
- Answer information requests.
- Cancel eligible requests.
- Confirm receipt.
- Report issues.
- View own requests.

### DATA_OWNER

- Review requests for owned assets.
- Approve or reject.
- Request more information.
- Add approval conditions.
- Limit columns, rows, period, and usage.
- Review risk and quality information.

### DATA_STEWARD

- Review metadata completeness.
- Assign missing owners when authorized.
- Participate in approval.
- Review feedback and issues.
- Propose metadata updates.
- View governance dashboards.

### IT_PROVISIONER

- View approved requests.
- Record provisioning work.
- Set delivery method.
- Mark data ready or delivered.
- Record technical restrictions.
- Record access expiration.
- Never override business approval.

### SECURITY_REVIEWER

- Review sensitive, high-risk, external-sharing, or restricted requests.
- Approve with conditions.
- Request changes.
- Reject.

### ADMIN

- Manage users and roles.
- Manage workflows.
- Manage risk rules.
- Manage SLA policies.
- View all audit records.
- Manage system settings.

### AUDITOR

- Read-only access to requests, approvals, and audit records.
- Cannot change decisions.
- Cannot access delivered datasets through the application.

Permissions must be enforced by the backend, not merely hidden in the UI.

---

## 12. Core data model

Create normalized SQLAlchemy models and Alembic migrations for:

### User

```text
id
external_id
email
display_name
department
role
active
created_at
updated_at
```

### DataRequest

```text
id
request_number
requester_id
title
business_purpose
expected_outcome
project_name
department
usage_type
access_type
requested_start_date
requested_end_date
retention_period_days
contains_personal_data
external_sharing
estimated_volume
urgency
status
risk_level
risk_score
current_step
version
submitted_at
approved_at
delivered_at
closed_at
created_at
updated_at
```

### RequestedAsset

```text
id
request_id
openmetadata_entity_id
entity_type
fully_qualified_name
display_name
openmetadata_href
owner_snapshot_json
domain_snapshot_json
classification_snapshot_json
quality_snapshot_json
requested_columns_json
row_filter_description
requested_date_range
access_level
purpose_specific_notes
```

### Approval

```text
id
request_id
approver_id
approval_type
sequence
status
decision
comments
conditions_json
decided_at
due_at
created_at
updated_at
```

### ProvisioningTask

```text
id
request_id
assignee_id
task_type
status
delivery_method
delivery_location
access_start_at
access_expires_at
technical_conditions
completion_notes
completed_at
created_at
updated_at
```

### RequestComment

```text
id
request_id
author_id
comment_type
body
visibility
created_at
```

### RequestAttachment

```text
id
request_id
uploaded_by_id
filename
mime_type
storage_key
size
created_at
```

### DataIssue

```text
id
request_id
requested_asset_id
reporter_id
category
severity
title
description
status
assigned_steward_id
root_cause
resolution
metadata_update_required
resolved_at
created_at
updated_at
```

### AuditEvent

```text
id
request_id
actor_id
action
entity_type
entity_id
previous_value_json
new_value_json
source_ip
user_agent
correlation_id
created_at
```

### Notification

```text
id
user_id
request_id
type
title
message
read_at
created_at
```

### WorkflowRule

```text
id
name
priority
condition_json
action_json
active
```

### RiskRule

```text
id
code
name
description
condition_json
score
severity
active
```

### SlaPolicy

```text
id
name
request_type
risk_level
review_hours
provisioning_hours
active
```

Do not store:

- Passwords
- Access tokens
- API secrets
- Actual source-system records
- Patient identifiers
- Customer identifiers
- Secret delivery URLs in audit JSON

---

## 13. Risk and governance assessment

Generate a local risk recommendation using OpenMetadata metadata and request details.

Example configurable rules:

- Public or Internal classification: low base risk.
- Confidential classification: medium base risk.
- Restricted classification: high base risk.
- PII or sensitive classification: add risk points.
- Missing owner: add risk and require steward assignment.
- Missing description: show metadata-quality warning.
- Failed quality tests: show a quality warning.
- Missing quality tests: show `quality not verified`.
- Cross-domain request: require additional review.
- External sharing: require Security or Privacy review.
- Large data volume: require IT review.
- Direct production access: high risk.
- Export containing personal data: high risk.
- Long retention period: add risk.
- Request for identifiers: add risk.
- Broad wildcard column selection: add risk.

The risk engine:

- Must be configurable.
- Must explain each score contribution.
- Must not silently approve requests.
- Only recommends a risk level and approval route.
- Must be covered by unit tests.

---

## 14. Request wizard

Create a multi-step request form.

### Step 1 — ค้นหาข้อมูล

- Global search.
- Search filters.
- Result cards or table.
- Add assets to a request basket.
- Compare selected assets.
- Display owner, domain, sensitivity, and quality summary.

### Step 2 — ตรวจสอบ Metadata

For every selected asset display:

- Description
- Owner
- Domain
- Glossary terms
- Sensitivity
- Data quality
- Lineage summary
- Metadata completeness
- Warnings
- Link to OpenMetadata

### Step 3 — ระบุวัตถุประสงค์การใช้ข้อมูล

Required fields:

- Request title
- Business purpose
- Expected outcome
- Project
- Department
- Usage method
- Why existing reports are insufficient
- Access type
- Requested date range
- Required columns
- Row filtering requirements
- Expected volume
- Access start and end dates
- Retention period
- Whether personal data is required
- Whether data will be shared externally
- External recipients when applicable
- Data protection measures
- Urgency and justification

### Step 4 — ตรวจสอบด้านธรรมาภิบาล

Display:

- Calculated risk level
- Risk reasons
- Sensitive tags
- Data-quality warnings
- Missing owner warning
- Missing description warning
- Proposed approval route
- Estimated SLA
- Usage conditions
- Required declarations

Declarations:

- Data will be used only for the approved purpose.
- Data will not be forwarded without permission.
- Personal data will be protected.
- Data will be deleted or access removed when the approval period ends.
- Data problems will be reported through the system.

### Step 5 — ยืนยันและส่งคำร้อง

- Full summary
- Selected assets
- Approval route
- Terms acceptance
- Submit action

Autosave after each step.

---

## 15. Approval experience

Create an Approval Inbox.

Display:

- Request summary
- Requester and department
- Business purpose
- Selected assets
- Owner and domain
- Requested columns
- Row filters
- Requested period
- Sensitivity
- Risk score and reasons
- Data-quality status
- Lineage summary
- Retention period
- External sharing
- Prior decisions
- Comments
- Attachments
- SLA timer

Actions:

- Approve
- Approve with conditions
- Request more information
- Reassign
- Reject

Reject and request-more-information require comments.

Approval conditions may include:

- Allowed columns
- Masked columns
- Row filters
- Aggregated data only
- No identifiers
- Read-only access
- Approved environment
- Export prohibited
- External sharing prohibited
- Access expiration
- Retention limit
- Mandatory acknowledgement

Use confirmation dialogs before final decisions.

---

## 16. Provisioning experience

Create an IT Provisioning Queue.

IT can record:

- Assignee
- Delivery type
- Database role
- BI report access
- Secure transfer
- API access
- Data extract
- Sandbox access
- Masked dataset
- Start date
- Expiration date
- Delivery location
- Technical notes
- Validation result
- Completion evidence

Provisioning statuses:

```text
TODO
IN_PROGRESS
BLOCKED
READY
DELIVERED
FAILED
CANCELLED
```

The first release does not need to execute database grants automatically.

Create a `ProvisioningAdapter`:

```text
grant_database_role()
revoke_database_role()
grant_dashboard_access()
create_secure_export()
verify_access()
schedule_revocation()
```

Provide a `MockProvisioningAdapter`.

Never display passwords or secret delivery URLs.

---

## 17. Feedback and issue management

Allow an issue to be reported from a delivered or in-use request.

Issue categories:

- Incorrect data
- Incomplete data
- Outdated data
- Duplicate data
- Definition unclear
- Access denied
- Performance problem
- Missing fields
- Sensitive data concern
- Other

Issue form:

- Related request
- Related asset
- Severity
- Description
- Expected result
- Actual result
- Observed date and time
- Attachment
- Whether work is blocked

Data Steward actions:

- Assign steward
- Set priority
- Add investigation notes
- Record root cause
- Record resolution
- Mark whether OpenMetadata needs updating
- Open asset in OpenMetadata
- Resolve and notify requester

When metadata appears incorrect, create a metadata change proposal.

Do not update OpenMetadata without explicit confirmation from an authorized user.

---

## 18. Required pages

### Public and authentication

```text
/login
/unauthorized
```

### Requester

```text
/dashboard
/catalog
/catalog/:entityType/:entityId
/requests
/requests/new
/requests/:requestId
/requests/:requestId/edit
/requests/:requestId/issue
```

### Approver

```text
/approvals
/approvals/:approvalId
```

### IT

```text
/provisioning
/provisioning/:taskId
```

### Data Steward

```text
/steward/dashboard
/steward/issues
/steward/issues/:issueId
/steward/metadata-gaps
```

### Admin

```text
/admin/users
/admin/workflows
/admin/risk-rules
/admin/sla
/admin/settings
/admin/audit
```

### Other

```text
/notifications
/profile
```

---

## 19. React Router structure

Use a structure similar to:

```tsx
const router = createBrowserRouter([
  {
    path: "/",
    element: <AuthenticatedLayout />,
    errorElement: <ErrorPage />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "dashboard", element: <DashboardPage /> },
      { path: "catalog", element: <CatalogPage /> },
      {
        path: "catalog/:entityType/:entityId",
        element: <CatalogDetailPage />,
      },
      { path: "requests", element: <RequestListPage /> },
      { path: "requests/new", element: <RequestWizardPage /> },
      { path: "requests/:requestId", element: <RequestDetailPage /> },
      { path: "requests/:requestId/edit", element: <RequestWizardPage /> },
      { path: "requests/:requestId/issue", element: <IssueCreatePage /> },
      { path: "approvals", element: <ApprovalInboxPage /> },
      { path: "approvals/:approvalId", element: <ApprovalDetailPage /> },
      { path: "provisioning", element: <ProvisioningQueuePage /> },
      { path: "provisioning/:taskId", element: <ProvisioningDetailPage /> },
      { path: "steward/dashboard", element: <StewardDashboardPage /> },
      { path: "steward/issues", element: <IssueListPage /> },
      { path: "steward/issues/:issueId", element: <IssueDetailPage /> },
      { path: "steward/metadata-gaps", element: <MetadataGapsPage /> },
      { path: "notifications", element: <NotificationsPage /> },
      { path: "profile", element: <ProfilePage /> },
      {
        path: "admin",
        element: <AdminLayout />,
        children: [
          { path: "users", element: <AdminUsersPage /> },
          { path: "workflows", element: <AdminWorkflowsPage /> },
          { path: "risk-rules", element: <AdminRiskRulesPage /> },
          { path: "sla", element: <AdminSlaPage /> },
          { path: "settings", element: <AdminSettingsPage /> },
          { path: "audit", element: <AdminAuditPage /> },
        ],
      },
    ],
  },
  { path: "/login", element: <LoginPage /> },
  { path: "/unauthorized", element: <UnauthorizedPage /> },
]);
```

Add route guards and permission checks.

Backend authorization remains authoritative.

---

## 20. API design

Create REST endpoints such as:

### Catalog

```text
GET /api/catalog/search
GET /api/catalog/entities/{entity_type}/{entity_id}
GET /api/catalog/entities/{entity_type}/{entity_id}/lineage
GET /api/catalog/entities/{entity_type}/{entity_id}/quality
GET /api/catalog/glossary-terms
GET /api/catalog/domains
GET /api/catalog/owners
```

### Requests

```text
GET /api/requests
POST /api/requests
GET /api/requests/{request_id}
PATCH /api/requests/{request_id}
POST /api/requests/{request_id}/submit
POST /api/requests/{request_id}/cancel
POST /api/requests/{request_id}/comments
POST /api/requests/{request_id}/confirm-receipt
```

### Approvals

```text
GET /api/approvals
POST /api/approvals/{approval_id}/approve
POST /api/approvals/{approval_id}/reject
POST /api/approvals/{approval_id}/request-information
POST /api/approvals/{approval_id}/reassign
```

### Provisioning

```text
GET /api/provisioning
GET /api/provisioning/{task_id}
PATCH /api/provisioning/{task_id}
POST /api/provisioning/{task_id}/complete
POST /api/provisioning/{task_id}/deliver
```

### Issues

```text
POST /api/issues
GET /api/issues
GET /api/issues/{issue_id}
PATCH /api/issues/{issue_id}
POST /api/issues/{issue_id}/resolve
```

### Other

```text
GET /api/audit
GET /api/dashboard/metrics
GET /api/notifications
POST /api/notifications/{notification_id}/read
GET /api/health
GET /api/health/openmetadata
```

Use:

- Pagination
- Sorting
- Filtering
- Typed response envelopes
- Typed error codes
- Correct HTTP status codes
- Idempotency keys for transition operations
- Correlation IDs
- Optimistic concurrency
- Pydantic validation
- Server-side permissions
- OpenAPI documentation

---

## 21. UI and visual design

Use the reference image as a conceptual guide, not as a pixel-for-pixel copy.

Visual direction:

- Enterprise blue primary color
- Dark navy navigation
- White content surfaces
- High-contrast status badges
- Rounded cards
- Clear workflow stepper
- Simple line icons
- Professional Thai typography
- Minimal decorative gradients
- Desktop-first and responsive
- WCAG-aware contrast and keyboard navigation

Primary navigation labels:

- ภาพรวม
- ค้นหาข้อมูล
- คำร้องของฉัน
- งานอนุมัติ
- จัดเตรียมข้อมูล
- ปัญหาข้อมูล
- การกำกับดูแล
- การตั้งค่า

Thai status labels:

```text
DRAFT = แบบร่าง
SUBMITTED = ส่งคำร้องแล้ว
UNDER_REVIEW = อยู่ระหว่างพิจารณา
NEED_MORE_INFORMATION = รอข้อมูลเพิ่มเติม
RESUBMITTED = ส่งข้อมูลเพิ่มเติมแล้ว
APPROVED = อนุมัติแล้ว
REJECTED = ไม่อนุมัติ
PROVISIONING = อยู่ระหว่างจัดเตรียมข้อมูล
PROVISIONING_BLOCKED = การจัดเตรียมติดขัด
READY_FOR_DELIVERY = พร้อมส่งมอบ
DELIVERED = ส่งมอบแล้ว
IN_USE = อยู่ระหว่างใช้งาน
ISSUE_REPORTED = แจ้งปัญหาแล้ว
INVESTIGATING = อยู่ระหว่างตรวจสอบ
RESOLVED = แก้ไขแล้ว
CLOSED = ปิดคำร้อง
CANCELLED = ยกเลิก
EXPIRED = หมดอายุ
```

Show a workflow timeline on every request detail page.

### Main dashboard workflow

At the top, show a clickable horizontal workflow:

```text
ต้องการข้อมูล
→ ค้นหาและเลือกข้อมูล
→ ส่งคำร้อง
→ พิจารณาอนุมัติ
→ จัดเตรียมข้อมูล
→ ส่งมอบข้อมูล
→ นำข้อมูลไปใช้งาน
```

Show branches:

- ไม่อนุมัติ
- ขอข้อมูลเพิ่มเติม
- พบปัญหา
- แจ้ง Data Steward
- แก้ไขและปรับปรุง Metadata

Every workflow node must:

- Be clickable.
- Filter requests at that stage.
- Display a request count.
- Show an SLA warning when applicable.
- Include a tooltip.
- Support horizontal scrolling on small screens.
- Avoid small text.

Add an OpenMetadata connection indicator.

---

## 22. Dashboards

### Requester dashboard

- Draft requests
- Waiting for approval
- Approved
- Provisioning
- Delivered
- Requests requiring action
- Open issues

### Governance dashboard

- Requests by status
- Average approval time
- Average provisioning time
- SLA compliance
- Approval rate
- Rejection rate
- Requests by domain
- Requests by department
- High-risk requests
- Sensitive-data requests
- Assets with missing owners
- Assets with missing descriptions
- Assets with failed quality tests
- Most requested assets
- Frequent issue categories

Filters:

- Date range
- Domain
- Department
- Risk
- Status

Do not use misleading charts.

Display metric definitions in tooltips.

---

## 23. Authentication

Create an authentication adapter.

Support:

- Mock authentication for local development
- OIDC-ready integration
- Keycloak-ready integration
- Azure AD-ready integration
- Google Workspace-ready integration

Do not hard-code production users or secrets.

In mock mode:

- Provide realistic users.
- Provide a role switcher.
- Clearly display that mock authentication is active.
- Disable the role switcher outside development.

---

## 24. Notifications

Create a `NotificationProvider` interface:

```text
send_in_app()
send_email()
send_chat_message()
```

Provide a mock implementation.

Create notifications for:

- Request submitted
- Request assigned
- More information requested
- Request resubmitted
- Request approved
- Request rejected
- Provisioning started
- Provisioning blocked
- Data ready
- Data delivered
- Access expiring
- Issue assigned
- Issue resolved
- SLA approaching breach
- SLA breached

---

## 25. Auditability

Every workflow action must record:

- Actor
- Role
- Timestamp
- Action
- Request
- Previous status
- New status
- Decision comment
- Conditions
- Source IP when available
- User agent
- Correlation ID

Audit records:

- Must not be editable through normal APIs.
- Must be searchable by authorized users.
- Must be exportable to CSV.
- Must exclude secrets and attachment contents.
- Must protect against spreadsheet formula injection.

---

## 26. Security requirements

Implement:

- Backend RBAC
- CSRF protection where applicable
- Secure cookies
- Input validation
- Output encoding
- Rate limiting
- File type validation
- File size validation
- Malware scanning adapter placeholder
- Environment-based secrets
- No secrets in frontend bundles
- No tokens in logs
- Immutable audit trail
- Permission-aware metadata masking
- IDOR prevention
- Workflow transition validation
- Signed attachment URLs
- Security headers
- Content Security Policy
- CORS allowlist
- SQL injection prevention through ORM
- CSV formula injection protection
- Safe error responses
- Dependency vulnerability scanning configuration

The application manages metadata and requests.

It must not copy actual clinical, financial, personal, or confidential dataset contents into PostgreSQL.

---

## 27. Testing

Add:

- Unit tests for workflow transitions
- Unit tests for risk rules
- Unit tests for role permissions
- Unit tests for OpenMetadata mapping
- API integration tests
- Repository tests
- Frontend component tests
- React Query integration tests
- End-to-end workflow tests
- Accessibility tests
- Security-focused authorization tests

Critical end-to-end scenario:

1. Requester searches for a PII-tagged table.
2. Requester submits an external-sharing request.
3. Risk engine returns high risk.
4. Data Owner reviews the request.
5. Security Reviewer is added automatically.
6. Both approve with conditions.
7. IT records masked-data delivery.
8. Requester confirms receipt.
9. Requester reports a quality issue.
10. Data Steward resolves the issue.
11. Data Steward proposes a metadata update.
12. The complete audit trail remains visible.

Additional scenarios:

- Rejection with a mandatory reason.
- Request more information and resubmission.
- Missing owner routing.
- Failed quality-test warning.
- Provisioning blocked and resumed.
- Access expiration.
- Unauthorized access attempt.
- Duplicate transition request using the same idempotency key.

---

## 28. Seed data

Create seed data containing:

- At least 12 users
- At least 7 roles
- At least 20 mock catalog assets
- At least 15 data requests
- At least 8 approvals
- At least 5 provisioning tasks
- At least 6 issues
- At least 10 notifications
- At least 100 audit events

Use Thai departments and realistic Thai-language examples.

Never use real patient, employee, or customer data.

---

## 29. Docker and deployment

Create:

- Frontend Dockerfile
- Backend Dockerfile
- Nginx configuration
- `docker-compose.yml` for frontend, backend, PostgreSQL, Nginx, and optional Redis only
- `.env.example`
- Health checks
- Database migration command
- Seed command
- Development and production profiles

Do not add OpenMetadata to `docker-compose.yml`.

The repository must treat OpenMetadata as pre-existing external infrastructure.

The React application must be built as static assets and served by Nginx or a CDN.

The backend must be deployed separately from the frontend.

Document:

- Local development
- Mock mode
- Real OpenMetadata connection
- Database migration
- Seed execution
- Test execution
- Production configuration
- Reverse proxy
- CORS
- OIDC integration
- Logging
- Backup and restore

---

## 30. Required deliverables

Generate:

1. Complete source code
2. `README.md`
3. Architecture overview
4. Mermaid architecture diagram
5. Mermaid workflow state diagram
6. Database models
7. Alembic migrations
8. Seed script
9. OpenMetadata client
10. Mock OpenMetadata adapter
11. Frontend API abstraction
12. Dockerfiles
13. Docker Compose
14. Nginx configuration
15. `.env.example`
16. API documentation
17. Test suite
18. Local setup instructions
19. Production deployment guidance
20. Security checklist
21. OpenMetadata integration checklist
22. Storybook or equivalent examples for important UI components when practical

The README must explain:

- What is stored in OpenMetadata.
- What is stored in PostgreSQL.
- How authentication works.
- How roles are mapped.
- How to connect a real OpenMetadata instance.
- How to enable mock mode.
- How to verify the OpenMetadata API version.
- How to run migrations.
- How to seed the database.
- How to run tests.
- How to deploy.

---

## 31. Implementation phases

### Phase 1 — Foundation

- Repository structure
- Frontend and backend bootstrapping
- Configuration
- PostgreSQL models
- Alembic migration
- Mock authentication
- Layout and navigation
- Seed data
- Docker Compose
- Health endpoints

### Phase 2 — Catalog and request creation

- Mock catalog search
- Asset details
- Metadata display
- Request basket
- Request wizard
- Draft autosave
- Request list
- Request detail

### Phase 3 — Workflow and approvals

- Workflow engine
- Risk engine
- Approval routing
- Approval inbox
- Approval decisions
- Audit trail
- Notifications

### Phase 4 — Provisioning and issue management

- Provisioning queue
- Delivery confirmation
- Issue reporting
- Steward investigation
- Metadata change proposal
- Governance dashboard

### Phase 5 — Existing OpenMetadata integration

- Existing server connectivity verification
- SSL verification behavior
- Authentication verification
- Installed version detection or confirmation
- Capability inventory
- Real search
- Entity details
- Lineage
- Data quality
- Owner and domain lookup
- Error handling
- Caching
- Retry
- Connection health
- Version-specific integration documentation

### Phase 6 — Hardening

- OIDC integration
- Security hardening
- Accessibility
- Performance
- Test coverage
- Production deployment documentation

At the end of every phase:

1. Run frontend type checking.
2. Run backend type checking or static analysis.
3. Run linting.
4. Run unit tests.
5. Run integration tests relevant to the phase.
6. Run end-to-end tests relevant to the phase.
7. Fix all errors.
8. Summarize files created or changed.
9. Show commands to run the application.
10. List unresolved risks explicitly.

Do not continue automatically to the next phase unless instructed.

---

## 32. Acceptance criteria

The project is acceptable only when:

- React runs independently against mocked backend APIs.
- The backend runs independently.
- No OpenMetadata token appears in browser code or storage.
- Requests can be created, saved, submitted, reviewed, approved, rejected, and resubmitted.
- Approved requests can be provisioned and marked delivered.
- Users can report issues.
- Stewards can resolve issues and propose metadata changes.
- Audit events are created for every meaningful action.
- Role permissions are enforced server-side.
- Mock mode works without OpenMetadata.
- Existing OpenMetadata integration is isolated behind an adapter and uses only verified capabilities.
- Tests cover critical workflow and authorization paths.
- Docker Compose starts the required local services.
- Documentation is sufficient for another developer to run the project.

---

## 33. Initial coding-agent output

Before writing implementation code, output:

1. Architecture Decision Record.
2. Recommended folder structure.
3. Database entity relationship summary.
4. Workflow transition matrix.
5. RBAC permission matrix.
6. Risk-rule matrix.
7. OpenMetadata capabilities requiring version verification.
8. REST API contract summary.
9. Phase 1 implementation plan.
10. Risks and assumptions.

Then implement **Phase 1 only**.

Do not generate placeholder core logic.

Do not claim tests pass unless they were actually executed.

---

# Suggested first command for the coding agent

```text
Read AUTOGOV_VIBE_CODING_PROMPT.md and inspect
docs/assets/autogov-workflow-reference.png.

An existing OpenMetadata server is already available.

Do not deploy another OpenMetadata instance.
Do not add OpenMetadata to Docker Compose.
Do not change, upgrade, restart, or reconfigure the existing OpenMetadata server.

Start with the Initial Coding-Agent Output section.
Then implement Phase 1 only.

Use React + TypeScript + Vite for the frontend.
Use FastAPI + PostgreSQL for the backend.
The frontend must never connect directly to OpenMetadata.

Before implementing catalog integration:
1. Read OpenMetadata settings from backend environment variables.
2. Verify health and connectivity.
3. Verify SSL and authentication.
4. Detect or confirm the installed version.
5. Inspect supported REST API capabilities.
6. Document confirmed endpoints and fields.
7. Implement only against verified capabilities.
8. Keep mock mode for tests and offline development.

Do not claim connectivity or passing tests unless they were actually executed.
Run all relevant checks and report actual results.
```
