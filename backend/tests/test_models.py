from app import models  # noqa: F401
from app.database.base import Base


def test_phase_one_schema_contains_all_core_tables() -> None:
    expected = {
        "users",
        "user_role_assignments",
        "auth_sessions",
        "oidc_login_states",
        "local_auth_tokens",
        "data_requests",
        "requested_assets",
        "approvals",
        "provisioning_tasks",
        "request_comments",
        "request_attachments",
        "data_issues",
        "metadata_change_proposals",
        "audit_events",
        "notifications",
        "workflow_rules",
        "risk_rules",
        "sla_policies",
        "policy_versions",
        "policy_risk_rules",
        "policy_workflow_rules",
    }

    assert expected == set(Base.metadata.tables)
