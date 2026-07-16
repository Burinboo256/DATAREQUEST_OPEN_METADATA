"""add phase two request fields

Revision ID: c82f4a1d6e33
Revises: 7b3d51c92a10
Create Date: 2026-07-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c82f4a1d6e33"
down_revision: str | None = "7b3d51c92a10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_requests",
        sa.Column("existing_reports_insufficient_reason", sa.Text(), nullable=True),
    )
    op.add_column("data_requests", sa.Column("external_recipients", sa.Text(), nullable=True))
    op.add_column(
        "data_requests", sa.Column("data_protection_measures", sa.Text(), nullable=True)
    )
    op.add_column(
        "data_requests",
        sa.Column(
            "declarations_json",
            sa.JSON(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "requested_assets", sa.Column("description_snapshot", sa.Text(), nullable=True)
    )
    op.create_unique_constraint(
        "uq_request_asset_entity",
        "requested_assets",
        ["request_id", "openmetadata_entity_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_request_asset_entity", "requested_assets", type_="unique")
    op.drop_column("requested_assets", "description_snapshot")
    op.drop_column("data_requests", "declarations_json")
    op.drop_column("data_requests", "data_protection_measures")
    op.drop_column("data_requests", "external_recipients")
    op.drop_column("data_requests", "existing_reports_insufficient_reason")
