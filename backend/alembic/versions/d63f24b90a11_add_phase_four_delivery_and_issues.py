"""add phase four delivery and issue fields

Revision ID: d63f24b90a11
Revises: a41d9c8e72f0
Create Date: 2026-07-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d63f24b90a11"
down_revision: str | None = "a41d9c8e72f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "provisioning_tasks",
        sa.Column("delivery_config_json", sa.JSON(), server_default="{}", nullable=False),
    )
    op.add_column("provisioning_tasks", sa.Column("validation_result", sa.Text()))
    op.add_column("provisioning_tasks", sa.Column("completion_evidence", sa.Text()))
    op.add_column("provisioning_tasks", sa.Column("blocked_reason", sa.Text()))
    op.add_column("provisioning_tasks", sa.Column("delivered_at", sa.DateTime(timezone=True)))
    op.add_column(
        "provisioning_tasks",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )

    op.add_column("data_issues", sa.Column("expected_result", sa.Text()))
    op.add_column("data_issues", sa.Column("actual_result", sa.Text()))
    op.add_column("data_issues", sa.Column("observed_at", sa.DateTime(timezone=True)))
    op.add_column(
        "data_issues",
        sa.Column("work_blocked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "data_issues",
        sa.Column("priority", sa.String(length=30), server_default="NORMAL", nullable=False),
    )
    op.add_column("data_issues", sa.Column("investigation_notes", sa.Text()))
    op.add_column(
        "data_issues",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )

    op.create_table(
        "metadata_change_proposals",
        sa.Column("issue_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("requested_asset_id", sa.Uuid()),
        sa.Column("proposed_by_id", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by_id", sa.Uuid()),
        sa.Column("change_type", sa.String(length=80), nullable=False),
        sa.Column("target_fqn", sa.String(length=1024), nullable=False),
        sa.Column("current_value_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("proposed_value_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("justification", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=40), server_default="PROPOSED", nullable=False),
        sa.Column("review_comments", sa.Text()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["issue_id"], ["data_issues.id"]),
        sa.ForeignKeyConstraint(["request_id"], ["data_requests.id"]),
        sa.ForeignKeyConstraint(["requested_asset_id"], ["requested_assets.id"]),
        sa.ForeignKeyConstraint(["proposed_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("metadata_change_proposals")
    op.drop_column("data_issues", "version")
    op.drop_column("data_issues", "investigation_notes")
    op.drop_column("data_issues", "priority")
    op.drop_column("data_issues", "work_blocked")
    op.drop_column("data_issues", "observed_at")
    op.drop_column("data_issues", "actual_result")
    op.drop_column("data_issues", "expected_result")
    op.drop_column("provisioning_tasks", "version")
    op.drop_column("provisioning_tasks", "delivered_at")
    op.drop_column("provisioning_tasks", "blocked_reason")
    op.drop_column("provisioning_tasks", "completion_evidence")
    op.drop_column("provisioning_tasks", "validation_result")
    op.drop_column("provisioning_tasks", "delivery_config_json")
