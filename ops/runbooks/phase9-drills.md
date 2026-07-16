# Phase 9 Acceptance Drills

Run these drills only in an approved isolated acceptance environment. Never include secrets, tokens, email addresses, raw source metadata, attachment contents, or personal data in evidence.

## Evidence Header

Record release digest, environment identifier, operator role, UTC and Asia/Bangkok timestamps, approved RPO/RTO targets, correlation IDs, start/end times, observed recovery, result, follow-up owner, and sanitized artifact path.

Copy `ops/phase9/acceptance-record.example.json` outside the repository, replace every
placeholder with approved references, and keep only HTTPS evidence links—never embed
credentials or raw evidence. Validate the completed record before sign-off:

```powershell
python scripts/phase9_acceptance_gate.py C:\approved-evidence\phase9-acceptance.json
```

The validator fails unless every dependency has an owner and acceptance environment,
both browser viewports pass, restore stays inside RPO/RTO, every outage alerts and
recovers, and all four required roles approve the release.

## Backup and Restore

1. Quiesce mutations or record the backup consistency timestamp.
2. Create encrypted PostgreSQL and attachment-volume backups from the same recovery point.
3. Restore into an empty isolated database and attachment volume; never overwrite the acceptance source.
4. Run `alembic upgrade head` against the restored database.
5. Compare request, approval, audit, issue, and attachment record counts.
6. Test one authorized signed attachment download and confirm one unauthorized download is denied.
7. Run all health and certification checks. Record measured RPO/RTO and securely remove the temporary restore.

## Application Rollback

1. Retain the previous signed backend/frontend image digests and a pre-deployment backup.
2. Deploy the release candidate, run migrations, and execute the browser smoke suite.
3. Repoint only application images to the previous digests; prefer schema-forward rollback.
4. Verify health, authentication, request reads, policy reads, and audit continuity.
5. Use Alembic downgrade only after migration-specific data-loss review and change approval.

## Dependency Outages

For each dependency, capture baseline health, introduce the approved reversible fault, observe the expected response/alert, restore service, and verify recovery:

| Dependency | Fault | Expected behavior |
| --- | --- | --- |
| OpenMetadata | Block route or return timeout/`401` | Catalog degrades explicitly; request transactions and stored snapshots remain available; no token/URL leaks |
| Identity provider | Block discovery/token/JWKS | New OIDC login fails with sanitized error; existing server sessions remain governed by expiry/revocation |
| SMTP | Block route or reject authentication | Local-auth email operation returns a generic result/error; failure metric and alert fire; no password is logged |
| Malware scanner | Timeout, `503`, infected response | Bounded retries occur for transient failure; infected content is rejected without storage; failure alert fires |
| PostgreSQL | Stop connection or reject login | Database health becomes unavailable; API errors are sanitized; no partial workflow transition is committed |

## Public Browser Smoke

From `frontend`, run `npm run e2e` with `E2E_BASE_URL` set to the approved release-candidate URL. The suite covers Chromium desktop and mobile viewports. For real identity-provider acceptance, repeat login/logout manually with the approved test identities because the automated suite uses isolated synthetic development identities.

## Completion Rule

Do not mark Phase 9 complete for a drill that was skipped, run against mocks, exceeded RPO/RTO, failed to alert, exposed sensitive data, or lacks an assigned remediation owner.
