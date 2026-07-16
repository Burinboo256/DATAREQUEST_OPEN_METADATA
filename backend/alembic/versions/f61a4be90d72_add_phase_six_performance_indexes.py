"""Add Phase 6 list and audit query indexes.

Revision ID: f61a4be90d72
Revises: e82f10b4c671
Create Date: 2026-07-14
"""

from alembic import op

revision = "f61a4be90d72"
down_revision = "e82f10b4c671"
branch_labels = None
depends_on = None


def upgrade() -> None:
    indexes = (
        (
            "ix_data_requests_requester_status_updated",
            "data_requests",
            ["requester_id", "status", "updated_at"],
        ),
        ("ix_data_requests_status_updated", "data_requests", ["status", "updated_at"]),
        ("ix_approvals_approver_status_due", "approvals", ["approver_id", "status", "due_at"]),
        ("ix_provisioning_tasks_status_updated", "provisioning_tasks", ["status", "updated_at"]),
        ("ix_provisioning_tasks_assignee_status", "provisioning_tasks", ["assignee_id", "status"]),
        ("ix_request_attachments_issue_created", "request_attachments", ["issue_id", "created_at"]),
        (
            "ix_data_issues_reporter_status_updated",
            "data_issues",
            ["reporter_id", "status", "updated_at"],
        ),
        (
            "ix_data_issues_steward_status_updated",
            "data_issues",
            ["assigned_steward_id", "status", "updated_at"],
        ),
        (
            "ix_metadata_proposals_status_updated",
            "metadata_change_proposals",
            ["status", "updated_at"],
        ),
        ("ix_audit_events_request_created", "audit_events", ["request_id", "created_at"]),
        ("ix_audit_events_actor_created", "audit_events", ["actor_id", "created_at"]),
        (
            "ix_audit_events_entity_created",
            "audit_events",
            ["entity_type", "entity_id", "created_at"],
        ),
        (
            "ix_notifications_user_read_created",
            "notifications",
            ["user_id", "read_at", "created_at"],
        ),
    )
    for name, table, columns in indexes:
        op.create_index(name, table, columns)


def downgrade() -> None:
    indexes = (
        ("ix_notifications_user_read_created", "notifications"),
        ("ix_audit_events_entity_created", "audit_events"),
        ("ix_audit_events_actor_created", "audit_events"),
        ("ix_audit_events_request_created", "audit_events"),
        ("ix_metadata_proposals_status_updated", "metadata_change_proposals"),
        ("ix_data_issues_steward_status_updated", "data_issues"),
        ("ix_data_issues_reporter_status_updated", "data_issues"),
        ("ix_request_attachments_issue_created", "request_attachments"),
        ("ix_provisioning_tasks_assignee_status", "provisioning_tasks"),
        ("ix_provisioning_tasks_status_updated", "provisioning_tasks"),
        ("ix_approvals_approver_status_due", "approvals"),
        ("ix_data_requests_status_updated", "data_requests"),
        ("ix_data_requests_requester_status_updated", "data_requests"),
    )
    for name, table in indexes:
        op.drop_index(name, table_name=table)
