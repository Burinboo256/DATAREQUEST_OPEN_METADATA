from app.models.enums import Role

CATALOG_READ = "catalog:read"
REQUEST_CREATE = "requests:create"
REQUEST_READ_OWN = "requests:read_own"
REQUEST_READ_ALL = "requests:read_all"
REQUEST_REVIEW = "requests:review"
PROVISIONING_MANAGE = "provisioning:manage"
ISSUE_REPORT = "issues:report"
ISSUE_MANAGE = "issues:manage"
GOVERNANCE_READ = "governance:read"
ADMIN_MANAGE = "admin:manage"
POLICY_READ = "policy:read"
POLICY_MANAGE = "policy:manage"
POLICY_PUBLISH = "policy:publish"
AUDIT_READ = "audit:read"

ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.REQUESTER: frozenset({CATALOG_READ, REQUEST_CREATE, REQUEST_READ_OWN, ISSUE_REPORT}),
    Role.DATA_OWNER: frozenset({CATALOG_READ, REQUEST_REVIEW, GOVERNANCE_READ}),
    Role.DATA_STEWARD: frozenset({CATALOG_READ, REQUEST_REVIEW, ISSUE_MANAGE, GOVERNANCE_READ}),
    Role.IT_PROVISIONER: frozenset({CATALOG_READ, PROVISIONING_MANAGE}),
    Role.SECURITY_REVIEWER: frozenset({CATALOG_READ, REQUEST_REVIEW, GOVERNANCE_READ}),
    Role.ADMIN: frozenset(
        {
            CATALOG_READ,
            REQUEST_CREATE,
            REQUEST_READ_OWN,
            REQUEST_READ_ALL,
            REQUEST_REVIEW,
            PROVISIONING_MANAGE,
            ISSUE_REPORT,
            ISSUE_MANAGE,
            GOVERNANCE_READ,
            ADMIN_MANAGE,
            POLICY_READ,
            POLICY_MANAGE,
            POLICY_PUBLISH,
            AUDIT_READ,
        }
    ),
    Role.AUDITOR: frozenset({CATALOG_READ, REQUEST_READ_ALL, GOVERNANCE_READ, AUDIT_READ}),
}


def permissions_for_role(role: Role) -> list[str]:
    return sorted(ROLE_PERMISSIONS[role])
