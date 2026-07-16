from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.enums import RequestStatus
from app.schemas.catalog import CatalogEntityType
from app.schemas.workflow import ApprovalRouteStep, ApprovalView, AuditEventView, RiskReason


class RequestAssetSelection(BaseModel):
    entity_id: str = Field(min_length=1, max_length=255)
    entity_type: CatalogEntityType
    requested_columns: list[str] = Field(default_factory=list, max_length=200)
    row_filter_description: str | None = Field(default=None, max_length=2000)
    requested_date_range: str | None = Field(default=None, max_length=255)
    access_level: str | None = Field(default=None, max_length=80)
    purpose_specific_notes: str | None = Field(default=None, max_length=2000)


class ResolvedRequestAsset(RequestAssetSelection):
    fully_qualified_name: str
    display_name: str
    description: str | None = None
    owners: list[dict[str, object]] = Field(default_factory=list)
    domains: list[dict[str, object]] = Field(default_factory=list)
    tags: list[dict[str, object]] = Field(default_factory=list)
    quality: dict[str, object] = Field(default_factory=dict)


class RequestDraftFields(BaseModel):
    title: str = Field(default="", max_length=255)
    business_purpose: str = Field(default="", max_length=5000)
    expected_outcome: str | None = Field(default=None, max_length=5000)
    project_name: str | None = Field(default=None, max_length=255)
    existing_reports_insufficient_reason: str | None = Field(default=None, max_length=5000)
    department: str = Field(default="", max_length=255)
    usage_type: str | None = Field(default=None, max_length=80)
    access_type: str | None = Field(default=None, max_length=80)
    requested_start_date: date | None = None
    requested_end_date: date | None = None
    retention_period_days: int | None = Field(default=None, ge=1, le=3650)
    contains_personal_data: bool = False
    external_sharing: bool = False
    external_recipients: str | None = Field(default=None, max_length=5000)
    data_protection_measures: str | None = Field(default=None, max_length=5000)
    estimated_volume: str | None = Field(default=None, max_length=80)
    urgency: str = Field(default="NORMAL", max_length=30)
    declarations: dict[str, bool] = Field(default_factory=dict)
    current_step: str = Field(default="catalog", max_length=80)
    assets: list[RequestAssetSelection] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_dates_and_external_recipients(self) -> "RequestDraftFields":
        if (
            self.requested_start_date
            and self.requested_end_date
            and self.requested_start_date > self.requested_end_date
        ):
            raise ValueError("requested_start_date must not be after requested_end_date")
        return self


class RequestDraftCreate(RequestDraftFields):
    pass


class RequestDraftUpdate(BaseModel):
    version: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=255)
    business_purpose: str | None = Field(default=None, max_length=5000)
    expected_outcome: str | None = Field(default=None, max_length=5000)
    project_name: str | None = Field(default=None, max_length=255)
    existing_reports_insufficient_reason: str | None = Field(default=None, max_length=5000)
    department: str | None = Field(default=None, max_length=255)
    usage_type: str | None = Field(default=None, max_length=80)
    access_type: str | None = Field(default=None, max_length=80)
    requested_start_date: date | None = None
    requested_end_date: date | None = None
    retention_period_days: int | None = Field(default=None, ge=1, le=3650)
    contains_personal_data: bool | None = None
    external_sharing: bool | None = None
    external_recipients: str | None = Field(default=None, max_length=5000)
    data_protection_measures: str | None = Field(default=None, max_length=5000)
    estimated_volume: str | None = Field(default=None, max_length=80)
    urgency: str | None = Field(default=None, max_length=30)
    declarations: dict[str, bool] | None = None
    current_step: str | None = Field(default=None, max_length=80)
    assets: list[RequestAssetSelection] | None = Field(default=None, max_length=50)


class RequestSubmit(BaseModel):
    version: int = Field(ge=1)


class RequestedAssetView(BaseModel):
    id: UUID
    entity_id: str
    entity_type: str
    fully_qualified_name: str
    display_name: str
    description: str | None
    owners: list[dict[str, object]]
    domains: list[dict[str, object]]
    tags: list[dict[str, object]]
    quality: dict[str, object]
    requested_columns: list[str]
    row_filter_description: str | None
    requested_date_range: str | None
    access_level: str | None
    purpose_specific_notes: str | None


class RequestSummary(BaseModel):
    id: UUID
    request_number: str
    title: str
    department: str
    status: RequestStatus
    current_step: str | None
    asset_count: int
    updated_at: datetime
    submitted_at: datetime | None
    version: int


class RequestListResponse(BaseModel):
    items: list[RequestSummary]
    total: int
    page: int
    page_size: int


class RequestDetail(BaseModel):
    id: UUID
    request_number: str
    requester_id: UUID
    requester_name: str
    title: str
    business_purpose: str
    expected_outcome: str | None
    project_name: str | None
    existing_reports_insufficient_reason: str | None
    department: str
    usage_type: str | None
    access_type: str | None
    requested_start_date: date | None
    requested_end_date: date | None
    retention_period_days: int | None
    contains_personal_data: bool
    external_sharing: bool
    external_recipients: str | None
    data_protection_measures: str | None
    estimated_volume: str | None
    urgency: str
    declarations: dict[str, bool]
    risk_level: str | None
    risk_score: float | None
    risk_reasons: list[RiskReason]
    approval_route: list[ApprovalRouteStep]
    estimated_review_hours: int | None
    status: RequestStatus
    current_step: str | None
    version: int
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    assets: list[RequestedAssetView]
    approvals: list[ApprovalView]
    timeline: list[AuditEventView]
    can_edit: bool
    can_submit: bool
    can_resubmit: bool
    can_cancel: bool
    can_confirm_receipt: bool
    can_report_issue: bool


class RequestTransitionResponse(BaseModel):
    id: UUID
    request_number: str
    status: RequestStatus
    version: int
    message: str
