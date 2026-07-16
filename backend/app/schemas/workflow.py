from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import RequestStatus

RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]


class RiskReason(BaseModel):
    code: str
    name: str
    description: str
    score: float
    severity: str


class ApprovalRouteStep(BaseModel):
    sequence: int
    approval_type: str
    label: str
    reason: str


class RiskAssessment(BaseModel):
    score: float
    level: RiskLevel
    reasons: list[RiskReason]
    approval_route: list[ApprovalRouteStep]
    estimated_review_hours: int
    policy_version_id: UUID | None = None
    policy_version_number: int | None = None


class ApprovalView(BaseModel):
    id: UUID
    approver_id: UUID
    approver_name: str
    approval_type: str
    round: int
    sequence: int
    status: str
    decision: str | None
    comments: str | None
    conditions: dict[str, object]
    decided_at: datetime | None
    due_at: datetime | None


class AuditEventView(BaseModel):
    id: UUID
    actor_id: UUID | None
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: str
    previous: dict[str, object]
    new: dict[str, object]
    correlation_id: str
    created_at: datetime


class RequestWorkflowView(BaseModel):
    request_id: UUID
    status: RequestStatus
    version: int
    risk: RiskAssessment | None
    approvals: list[ApprovalView]
    timeline: list[AuditEventView]


class WorkflowActionRequest(BaseModel):
    version: int = Field(ge=1)
    comments: str | None = Field(default=None, max_length=5000)
    conditions: dict[str, object] = Field(default_factory=dict)


class ReassignApprovalRequest(BaseModel):
    version: int = Field(ge=1)
    approver_id: UUID
    comments: str = Field(min_length=1, max_length=5000)


class WorkflowTransitionResponse(BaseModel):
    request_id: UUID
    request_number: str
    status: RequestStatus
    version: int
    approval_id: UUID | None = None
    message: str
