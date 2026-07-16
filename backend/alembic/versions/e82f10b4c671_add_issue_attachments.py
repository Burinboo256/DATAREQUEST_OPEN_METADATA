"""add issue attachment ownership and scan status

Revision ID: e82f10b4c671
Revises: d63f24b90a11
Create Date: 2026-07-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e82f10b4c671"
down_revision: str | None = "d63f24b90a11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("request_attachments", sa.Column("issue_id", sa.Uuid()))
    op.add_column(
        "request_attachments",
        sa.Column("scan_status", sa.String(length=30), server_default="CLEAN", nullable=False),
    )
    op.create_foreign_key(
        "fk_request_attachments_issue_id",
        "request_attachments",
        "data_issues",
        ["issue_id"],
        ["id"],
    )
    op.create_index("ix_request_attachments_issue_id", "request_attachments", ["issue_id"])


def downgrade() -> None:
    op.drop_index("ix_request_attachments_issue_id", table_name="request_attachments")
    op.drop_constraint(
        "fk_request_attachments_issue_id", "request_attachments", type_="foreignkey"
    )
    op.drop_column("request_attachments", "scan_status")
    op.drop_column("request_attachments", "issue_id")
