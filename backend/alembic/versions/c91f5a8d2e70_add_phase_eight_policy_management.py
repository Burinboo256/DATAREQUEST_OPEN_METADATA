"""Add Phase 8 versioned risk and approval policies.

Revision ID: c91f5a8d2e70
Revises: b72e9d3a410f
Create Date: 2026-07-14
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from alembic import op

revision = "c91f5a8d2e70"
down_revision = "b72e9d3a410f"
branch_labels = None
depends_on = None


RISK_RULES = (
    ("PERSONAL_DATA", "Personal data requested", "The request explicitly includes personal data.", "contains_personal_data", 30.0, "HIGH"),
    ("EXTERNAL_SHARING", "External sharing", "Data will be shared with a party outside the organization.", "external_sharing", 30.0, "HIGH"),
    ("RESTRICTED_DATA", "Restricted classification", "At least one selected asset is classified as restricted.", "restricted_data", 40.0, "HIGH"),
    ("CONFIDENTIAL_DATA", "Confidential classification", "At least one selected asset is classified as confidential.", "confidential_data", 20.0, "MEDIUM"),
    ("SENSITIVE_DATA", "Sensitive metadata tag", "At least one selected asset has a sensitive or PII tag.", "sensitive_tag", 30.0, "HIGH"),
    ("MISSING_OWNER", "Missing data owner", "At least one selected asset has no owner in its metadata snapshot.", "missing_owner", 15.0, "MEDIUM"),
    ("MISSING_DESCRIPTION", "Missing description", "At least one selected asset has no metadata description.", "missing_description", 5.0, "LOW"),
    ("QUALITY_WARNING", "Data quality warning", "Quality is unavailable, not verified, or reports a warning.", "quality_warning", 5.0, "MEDIUM"),
    ("CROSS_DOMAIN", "Cross-domain request", "Selected assets span more than one data domain.", "cross_domain", 15.0, "MEDIUM"),
    ("LARGE_VOLUME", "Large data volume", "The expected data volume is large.", "large_volume", 15.0, "MEDIUM"),
    ("DIRECT_PRODUCTION_ACCESS", "Direct production access", "The requested access method indicates direct production access.", "direct_production_access", 25.0, "HIGH"),
    ("LONG_RETENTION", "Long retention period", "The requested retention period is longer than one year.", "long_retention", 10.0, "MEDIUM"),
    ("IDENTIFIER_COLUMNS", "Identifier columns requested", "Requested columns appear to contain direct identifiers.", "identifier_columns", 15.0, "HIGH"),
    ("WILDCARD_COLUMNS", "Broad column selection", "No explicit column restriction was provided for at least one table.", "wildcard_columns", 10.0, "MEDIUM"),
)


def _condition(field: str, *, match: str = "ALL") -> dict[str, Any]:
    return {
        "match": match,
        "predicates": [{"field": field, "operator": "eq", "value": True}],
    }


def _insert_rows(table: sa.TableClause, rows: Iterable[dict[str, Any]]) -> None:
    op.bulk_insert(table, list(rows))


def upgrade() -> None:
    op.create_table(
        "policy_versions",
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("based_on_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("published_by_id", sa.Uuid(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lock_version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["based_on_id"], ["policy_versions.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"]),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'RETIRED')",
            name="ck_policy_versions_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version", name="uq_policy_versions_version"),
    )
    op.create_index(
        "ix_policy_versions_status_version",
        "policy_versions",
        ["status", "version"],
    )
    op.create_index(
        "uq_policy_versions_single_published",
        "policy_versions",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'PUBLISHED'"),
        sqlite_where=sa.text("status = 'PUBLISHED'"),
    )
    op.create_table(
        "policy_risk_rules",
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("condition_json", sa.JSON(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("severity", sa.String(length=30), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "policy_version_id", "code", name="uq_policy_risk_rule_code"
        ),
    )
    op.create_index(
        "ix_policy_risk_rules_version_priority",
        "policy_risk_rules",
        ["policy_version_id", "priority"],
    )
    op.create_table(
        "policy_workflow_rules",
        sa.Column("policy_version_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("condition_json", sa.JSON(), nullable=False),
        sa.Column("steps_json", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "policy_version_id", "code", name="uq_policy_workflow_rule_code"
        ),
    )
    op.create_index(
        "ix_policy_workflow_rules_version_priority",
        "policy_workflow_rules",
        ["policy_version_id", "priority"],
    )
    op.add_column("data_requests", sa.Column("policy_version_id", sa.Uuid(), nullable=True))
    op.add_column(
        "data_requests", sa.Column("policy_version_number", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "fk_data_requests_policy_version",
        "data_requests",
        "policy_versions",
        ["policy_version_id"],
        ["id"],
    )

    policy_id = uuid.uuid4()
    policy_versions = sa.table(
        "policy_versions",
        sa.column("id", sa.Uuid()),
        sa.column("version", sa.Integer()),
        sa.column("status", sa.String()),
        sa.column("title", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("lock_version", sa.Integer()),
        sa.column("published_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        policy_versions,
        [
            {
                "id": policy_id,
                "version": 1,
                "status": "PUBLISHED",
                "title": "Default governance policy",
                "description": "Baseline migrated risk and sequential approval policy.",
                "lock_version": 2,
                "published_at": datetime.now(UTC),
            }
        ],
    )
    risk_table = sa.table(
        "policy_risk_rules",
        sa.column("id", sa.Uuid()),
        sa.column("policy_version_id", sa.Uuid()),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("priority", sa.Integer()),
        sa.column("condition_json", sa.JSON()),
        sa.column("score", sa.Float()),
        sa.column("severity", sa.String()),
        sa.column("enabled", sa.Boolean()),
    )
    _insert_rows(
        risk_table,
        (
            {
                "id": uuid.uuid4(),
                "policy_version_id": policy_id,
                "code": code,
                "name": name,
                "description": description,
                "priority": index * 10,
                "condition_json": _condition(field),
                "score": score,
                "severity": severity,
                "enabled": True,
            }
            for index, (code, name, description, field, score, severity) in enumerate(
                RISK_RULES, start=1
            )
        ),
    )
    workflow_table = sa.table(
        "policy_workflow_rules",
        sa.column("id", sa.Uuid()),
        sa.column("policy_version_id", sa.Uuid()),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("priority", sa.Integer()),
        sa.column("condition_json", sa.JSON()),
        sa.column("steps_json", sa.JSON()),
        sa.column("enabled", sa.Boolean()),
    )
    _insert_rows(
        workflow_table,
        [
            {
                "id": uuid.uuid4(),
                "policy_version_id": policy_id,
                "code": "BASE_OWNER_REVIEW",
                "name": "Data owner review",
                "description": "Every data request requires business ownership review.",
                "priority": 10,
                "condition_json": _condition("always"),
                "steps_json": [{"approval_type": "DATA_OWNER", "label": "Data Owner", "reason": "Business ownership review is required for every data request."}],
                "enabled": True,
            },
            {
                "id": uuid.uuid4(),
                "policy_version_id": policy_id,
                "code": "GOVERNANCE_METADATA_REVIEW",
                "name": "Metadata governance review",
                "description": "Metadata quality and cross-domain concerns require steward review.",
                "priority": 20,
                "condition_json": {
                    "match": "ANY",
                    "predicates": [
                        {"field": field, "operator": "eq", "value": True}
                        for field in ("missing_owner", "quality_warning", "cross_domain", "missing_description")
                    ],
                },
                "steps_json": [{"approval_type": "DATA_STEWARD", "label": "Data Steward", "reason": "Metadata quality or cross-domain governance review is required."}],
                "enabled": True,
            },
            {
                "id": uuid.uuid4(),
                "policy_version_id": policy_id,
                "code": "SECURITY_RISK_REVIEW",
                "name": "Security review",
                "description": "High-risk or sensitive use requires security review.",
                "priority": 30,
                "condition_json": {
                    "match": "ANY",
                    "predicates": [
                        {"field": "risk_level", "operator": "eq", "value": "HIGH"},
                        *[
                            {"field": field, "operator": "eq", "value": True}
                            for field in ("contains_personal_data", "external_sharing", "restricted_data", "confidential_data", "sensitive_tag")
                        ],
                    ],
                },
                "steps_json": [{"approval_type": "SECURITY_REVIEWER", "label": "Security Reviewer", "reason": "Sensitive, high-risk, or external use requires security review."}],
                "enabled": True,
            },
        ],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_data_requests_policy_version", "data_requests", type_="foreignkey"
    )
    op.drop_column("data_requests", "policy_version_number")
    op.drop_column("data_requests", "policy_version_id")
    op.drop_index(
        "ix_policy_workflow_rules_version_priority", table_name="policy_workflow_rules"
    )
    op.drop_table("policy_workflow_rules")
    op.drop_index("ix_policy_risk_rules_version_priority", table_name="policy_risk_rules")
    op.drop_table("policy_risk_rules")
    op.drop_index("uq_policy_versions_single_published", table_name="policy_versions")
    op.drop_index("ix_policy_versions_status_version", table_name="policy_versions")
    op.drop_table("policy_versions")
