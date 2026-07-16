from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import RequestStatus
from app.schemas.requests import RequestedAssetView
from app.schemas.workflow import ApprovalView, RiskAssessment


class ApprovalSummary(BaseModel):
    id: UUID
    request_id: UUID
    request_number: str
    request_title: str
    requester_name: str
    department: str
    approval_type: str
    sequence: int
    status: str
    request_status: RequestStatus
    risk_level: str | None
    risk_score: float | None
    due_at: datetime | None
    created_at: datetime


class ApprovalListResponse(BaseModel):
    items: list[ApprovalSummary]
    total: int
    page: int
    page_size: int


class ApprovalRequestSummary(BaseModel):
    id: UUID
    request_number: str
    title: str
    requester_name: str
    department: str
    business_purpose: str
    expected_outcome: str | None
    requested_start_date: str | None
    requested_end_date: str | None
    retention_period_days: int | None
    contains_personal_data: bool
    external_sharing: bool
    estimated_volume: str | None
    status: RequestStatus
    version: int
    assets: list[RequestedAssetView]


class ApprovalDetail(BaseModel):
    approval: ApprovalView
    request: ApprovalRequestSummary
    risk: RiskAssessment | None
    prior_approvals: list[ApprovalView]
    can_decide: bool
    can_reassign: bool

