"""add phase three workflow fields

Revision ID: a41d9c8e72f0
Revises: c82f4a1d6e33
Create Date: 2026-07-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a41d9c8e72f0"
down_revision: str | None = "c82f4a1d6e33"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_requests",
        sa.Column("risk_reasons_json", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column(
        "data_requests",
        sa.Column("approval_route_json", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column("data_requests", sa.Column("estimated_review_hours", sa.Integer()))
    op.add_column(
        "approvals",
        sa.Column("round", sa.Integer(), server_default="1", nullable=False),
    )
    op.drop_constraint("uq_approval_sequence", "approvals", type_="unique")
    op.create_unique_constraint(
        "uq_approval_round_sequence",
        "approvals",
        ["request_id", "round", "sequence"],
    )
    op.add_column("audit_events", sa.Column("idempotency_key", sa.String(length=255)))
    op.create_index(
        "ix_audit_actor_action_idempotency",
        "audit_events",
        ["actor_id", "action", "idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_audit_actor_action_idempotency", table_name="audit_events")
    op.drop_column("audit_events", "idempotency_key")
    op.drop_constraint("uq_approval_round_sequence", "approvals", type_="unique")
    op.create_unique_constraint(
        "uq_approval_sequence", "approvals", ["request_id", "sequence"]
    )
    op.drop_column("approvals", "round")
    op.drop_column("data_requests", "estimated_review_hours")
    op.drop_column("data_requests", "approval_route_json")
    op.drop_column("data_requests", "risk_reasons_json")
