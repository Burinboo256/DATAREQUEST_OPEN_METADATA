import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import RequestStatus, Role, RoleScopeType


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    external_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    department: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(512))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requests: Mapped[list["DataRequest"]] = relationship(back_populates="requester")
    role_assignments: Mapped[list["UserRoleAssignment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    auth_sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class UserRoleAssignment(IdMixin, TimestampMixin, Base):
    __tablename__ = "user_role_assignments"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "role",
            "scope_type",
            "scope_value",
            name="uq_user_role_scope",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False), nullable=False)
    scope_type: Mapped[RoleScopeType] = mapped_column(
        Enum(RoleScopeType, native_enum=False), default=RoleScopeType.GLOBAL, nullable=False
    )
    scope_value: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="MANUAL", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped[User] = relationship(back_populates="role_assignments")


class AuthSession(IdMixin, Base):
    __tablename__ = "auth_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    active_role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="auth_sessions")


class OidcLoginState(IdMixin, Base):
    __tablename__ = "oidc_login_states"

    state_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    nonce: Mapped[str] = mapped_column(String(128), nullable=False)
    code_verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LocalAuthToken(IdMixin, Base):
    __tablename__ = "local_auth_tokens"
    __table_args__ = (
        Index("ix_local_auth_tokens_user_purpose", "user_id", "purpose", "expires_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship()


class DataRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "data_requests"
    __table_args__ = (
        Index("ix_data_requests_requester_status_updated", "requester_id", "status", "updated_at"),
        Index("ix_data_requests_status_updated", "status", "updated_at"),
    )

    request_number: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    business_purpose: Mapped[str] = mapped_column(Text, nullable=False)
    expected_outcome: Mapped[str | None] = mapped_column(Text)
    project_name: Mapped[str | None] = mapped_column(String(255))
    existing_reports_insufficient_reason: Mapped[str | None] = mapped_column(Text)
    department: Mapped[str] = mapped_column(String(255), nullable=False)
    usage_type: Mapped[str | None] = mapped_column(String(80))
    access_type: Mapped[str | None] = mapped_column(String(80))
    requested_start_date: Mapped[date | None] = mapped_column(Date)
    requested_end_date: Mapped[date | None] = mapped_column(Date)
    retention_period_days: Mapped[int | None] = mapped_column(Integer)
    contains_personal_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    external_sharing: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    external_recipients: Mapped[str | None] = mapped_column(Text)
    data_protection_measures: Mapped[str | None] = mapped_column(Text)
    declarations_json: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict, nullable=False)
    estimated_volume: Mapped[str | None] = mapped_column(String(80))
    urgency: Mapped[str] = mapped_column(String(30), default="NORMAL", nullable=False)
    status: Mapped[RequestStatus] = mapped_column(
        Enum(RequestStatus, native_enum=False), default=RequestStatus.DRAFT, nullable=False
    )
    risk_level: Mapped[str | None] = mapped_column(String(30))
    risk_score: Mapped[float | None] = mapped_column(Float)
    risk_reasons_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    approval_route_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    policy_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("policy_versions.id")
    )
    policy_version_number: Mapped[int | None] = mapped_column(Integer)
    estimated_review_hours: Mapped[int | None] = mapped_column(Integer)
    current_step: Mapped[str | None] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requester: Mapped[User] = relationship(back_populates="requests")
    assets: Mapped[list["RequestedAsset"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )
    provisioning_tasks: Mapped[list["ProvisioningTask"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )


class RequestedAsset(IdMixin, Base):
    __tablename__ = "requested_assets"
    __table_args__ = (
        UniqueConstraint("request_id", "openmetadata_entity_id", name="uq_request_asset_entity"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    openmetadata_entity_id: Mapped[str] = mapped_column(String(255), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    fully_qualified_name: Mapped[str] = mapped_column(String(1024), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description_snapshot: Mapped[str | None] = mapped_column(Text)
    openmetadata_href: Mapped[str | None] = mapped_column(String(2048))
    owner_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    domain_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    classification_snapshot_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    quality_snapshot_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    requested_columns_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    row_filter_description: Mapped[str | None] = mapped_column(Text)
    requested_date_range: Mapped[str | None] = mapped_column(String(255))
    access_level: Mapped[str | None] = mapped_column(String(80))
    purpose_specific_notes: Mapped[str | None] = mapped_column(Text)

    request: Mapped[DataRequest] = relationship(back_populates="assets")
    issues: Mapped[list["DataIssue"]] = relationship(back_populates="requested_asset")


class Approval(IdMixin, TimestampMixin, Base):
    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint(
            "request_id", "round", "sequence", name="uq_approval_round_sequence"
        ),
        Index("ix_approvals_approver_status_due", "approver_id", "status", "due_at"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    approver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    approval_type: Mapped[str] = mapped_column(String(80), nullable=False)
    round: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="PENDING", nullable=False)
    decision: Mapped[str | None] = mapped_column(String(40))
    comments: Mapped[str | None] = mapped_column(Text)
    conditions_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    request: Mapped[DataRequest] = relationship(back_populates="approvals")
    approver: Mapped[User] = relationship()


class ProvisioningTask(IdMixin, TimestampMixin, Base):
    __tablename__ = "provisioning_tasks"
    __table_args__ = (
        Index("ix_provisioning_tasks_status_updated", "status", "updated_at"),
        Index("ix_provisioning_tasks_assignee_status", "assignee_id", "status"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="TODO", nullable=False)
    delivery_method: Mapped[str | None] = mapped_column(String(80))
    delivery_location: Mapped[str | None] = mapped_column(String(512))
    access_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    technical_conditions: Mapped[str | None] = mapped_column(Text)
    delivery_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    validation_result: Mapped[str | None] = mapped_column(Text)
    completion_evidence: Mapped[str | None] = mapped_column(Text)
    blocked_reason: Mapped[str | None] = mapped_column(Text)
    completion_notes: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    request: Mapped[DataRequest] = relationship(back_populates="provisioning_tasks")
    assignee: Mapped[User | None] = relationship()


class RequestComment(IdMixin, Base):
    __tablename__ = "request_comments"

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    comment_type: Mapped[str] = mapped_column(String(40), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(String(40), default="INTERNAL", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RequestAttachment(IdMixin, Base):
    __tablename__ = "request_attachments"
    __table_args__ = (
        Index("ix_request_attachments_issue_id", "issue_id"),
        Index("ix_request_attachments_issue_created", "issue_id", "created_at"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    issue_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_issues.id"))
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    scan_status: Mapped[str] = mapped_column(String(30), default="CLEAN", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DataIssue(IdMixin, TimestampMixin, Base):
    __tablename__ = "data_issues"
    __table_args__ = (
        Index("ix_data_issues_reporter_status_updated", "reporter_id", "status", "updated_at"),
        Index(
            "ix_data_issues_steward_status_updated",
            "assigned_steward_id",
            "status",
            "updated_at",
        ),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    requested_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("requested_assets.id"))
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    expected_result: Mapped[str | None] = mapped_column(Text)
    actual_result: Mapped[str | None] = mapped_column(Text)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    work_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="NORMAL", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="OPEN", nullable=False)
    assigned_steward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    investigation_notes: Mapped[str | None] = mapped_column(Text)
    root_cause: Mapped[str | None] = mapped_column(Text)
    resolution: Mapped[str | None] = mapped_column(Text)
    metadata_update_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    requested_asset: Mapped[RequestedAsset | None] = relationship(back_populates="issues")
    request: Mapped[DataRequest] = relationship()
    reporter: Mapped[User] = relationship(foreign_keys=[reporter_id])
    assigned_steward: Mapped[User | None] = relationship(foreign_keys=[assigned_steward_id])


class MetadataChangeProposal(IdMixin, TimestampMixin, Base):
    __tablename__ = "metadata_change_proposals"
    __table_args__ = (Index("ix_metadata_proposals_status_updated", "status", "updated_at"),)

    issue_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_issues.id"), nullable=False)
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    requested_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("requested_assets.id"))
    proposed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    change_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_fqn: Mapped[str] = mapped_column(String(1024), nullable=False)
    current_value_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    proposed_value_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="PROPOSED", nullable=False)
    review_comments: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    issue: Mapped[DataIssue] = relationship()
    requested_asset: Mapped[RequestedAsset | None] = relationship()
    proposed_by: Mapped[User] = relationship(foreign_keys=[proposed_by_id])
    reviewed_by: Mapped[User | None] = relationship(foreign_keys=[reviewed_by_id])


class AuditEvent(IdMixin, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_request_created", "request_id", "created_at"),
        Index("ix_audit_events_actor_created", "actor_id", "created_at"),
        Index("ix_audit_events_entity_created", "entity_type", "entity_id", "created_at"),
        Index(
            "ix_audit_actor_action_idempotency",
            "actor_id",
            "action",
            "idempotency_key",
            unique=True,
        ),
    )

    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_requests.id"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(255), nullable=False)
    previous_value_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    new_value_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
    correlation_id: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class Notification(IdMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_read_created", "user_id", "read_at", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_requests.id"))
    type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class WorkflowRule(IdMixin, Base):
    __tablename__ = "workflow_rules"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    action_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RiskRule(IdMixin, Base):
    __tablename__ = "risk_rules"

    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(30), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PolicyVersion(IdMixin, TimestampMixin, Base):
    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("version", name="uq_policy_versions_version"),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'RETIRED')",
            name="ck_policy_versions_status",
        ),
        Index("ix_policy_versions_status_version", "status", "version"),
        Index(
            "uq_policy_versions_single_published",
            "status",
            unique=True,
            postgresql_where=text("status = 'PUBLISHED'"),
            sqlite_where=text("status = 'PUBLISHED'"),
        ),
    )

    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    based_on_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("policy_versions.id"))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    published_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    risk_rules: Mapped[list["PolicyRiskRule"]] = relationship(
        back_populates="policy_version",
        cascade="all, delete-orphan",
        order_by="PolicyRiskRule.priority",
    )
    workflow_rules: Mapped[list["PolicyWorkflowRule"]] = relationship(
        back_populates="policy_version",
        cascade="all, delete-orphan",
        order_by="PolicyWorkflowRule.priority",
    )


class PolicyRiskRule(IdMixin, Base):
    __tablename__ = "policy_risk_rules"
    __table_args__ = (
        UniqueConstraint("policy_version_id", "code", name="uq_policy_risk_rule_code"),
        Index("ix_policy_risk_rules_version_priority", "policy_version_id", "priority"),
    )

    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(30), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    policy_version: Mapped[PolicyVersion] = relationship(back_populates="risk_rules")


class PolicyWorkflowRule(IdMixin, Base):
    __tablename__ = "policy_workflow_rules"
    __table_args__ = (
        UniqueConstraint("policy_version_id", "code", name="uq_policy_workflow_rule_code"),
        Index("ix_policy_workflow_rules_version_priority", "policy_version_id", "priority"),
    )

    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    policy_version: Mapped[PolicyVersion] = relationship(back_populates="workflow_rules")


class SlaPolicy(IdMixin, Base):
    __tablename__ = "sla_policies"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    request_type: Mapped[str] = mapped_column(String(80), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False)
    review_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    provisioning_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
