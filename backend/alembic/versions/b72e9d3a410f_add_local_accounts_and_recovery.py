"""Add local accounts and recovery tokens.

Revision ID: b72e9d3a410f
Revises: f61a4be90d72
Create Date: 2026-07-14
"""

import sqlalchemy as sa

from alembic import op

revision = "b72e9d3a410f"
down_revision = "f61a4be90d72"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=512), nullable=True))
    op.add_column(
        "users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "local_auth_tokens",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_local_auth_tokens_token_hash",
        "local_auth_tokens",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_local_auth_tokens_user_purpose",
        "local_auth_tokens",
        ["user_id", "purpose", "expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_local_auth_tokens_user_purpose", table_name="local_auth_tokens")
    op.drop_index("ix_local_auth_tokens_token_hash", table_name="local_auth_tokens")
    op.drop_table("local_auth_tokens")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "password_hash")
