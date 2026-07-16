"""add oidc sessions and role assignments

Revision ID: 7b3d51c92a10
Revises: 56d23df01e84
Create Date: 2026-07-13
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7b3d51c92a10"
down_revision: str | None = "56d23df01e84"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

role_enum = sa.Enum(
    "REQUESTER",
    "DATA_OWNER",
    "DATA_STEWARD",
    "IT_PROVISIONER",
    "SECURITY_REVIEWER",
    "ADMIN",
    "AUDITOR",
    name="role",
    native_enum=False,
)
scope_enum = sa.Enum(
    "GLOBAL",
    "DEPARTMENT",
    "DOMAIN",
    "ASSET",
    name="rolescopetype",
    native_enum=False,
)


def upgrade() -> None:
    op.create_table(
        "user_role_assignments",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", role_enum, nullable=False),
        sa.Column("scope_type", scope_enum, nullable=False),
        sa.Column("scope_value", sa.String(length=1024), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "role", "scope_type", "scope_value", name="uq_user_role_scope"
        ),
    )
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("active_role", role_enum, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])
    op.create_index(
        "ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"], unique=True
    )
    op.create_table(
        "oidc_login_states",
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("nonce", sa.String(length=128), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_oidc_login_states_expires_at", "oidc_login_states", ["expires_at"])
    op.create_index(
        "ix_oidc_login_states_state_hash", "oidc_login_states", ["state_hash"], unique=True
    )

    assignments = sa.table(
        "user_role_assignments",
        sa.column("id", sa.Uuid()),
        sa.column("user_id", sa.Uuid()),
        sa.column("role", role_enum),
        sa.column("scope_type", scope_enum),
        sa.column("scope_value", sa.String()),
        sa.column("source", sa.String()),
        sa.column("active", sa.Boolean()),
    )
    users = op.get_bind().execute(sa.text("SELECT id, role FROM users")).mappings()
    op.bulk_insert(
        assignments,
        [
            {
                "id": uuid.uuid4(),
                "user_id": row["id"],
                "role": row["role"],
                "scope_type": "GLOBAL",
                "scope_value": "",
                "source": "MIGRATION",
                "active": True,
            }
            for row in users
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_oidc_login_states_state_hash", table_name="oidc_login_states")
    op.drop_index("ix_oidc_login_states_expires_at", table_name="oidc_login_states")
    op.drop_table("oidc_login_states")
    op.drop_index("ix_auth_sessions_token_hash", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_expires_at", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_table("user_role_assignments")
