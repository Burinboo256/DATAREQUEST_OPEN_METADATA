from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import RequestStatus

IssueStatus = Literal["OPEN", "INVESTIGATING", "RESOLVED", "CANCELLED"]


class IssueCreate(BaseModel):
    request_id: UUID
    requested_asset_id: UUID | None = None
    category: str = Field(min_length=1, max_length=80)
    severity: str = Field(min_length=1, max_length=30)
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=5000)
    expected_result: str | None = Field(default=None, max_length=5000)
    actual_result: str | None = Field(default=None, max_length=5000)
    observed_at: datetime | None = None
    work_blocked: bool = False


class IssueUpdate(BaseModel):
    version: int = Field(ge=1)
    assigned_steward_id: UUID | None = None
    priority: str | None = Field(default=None, max_length=30)
    status: IssueStatus | None = None
    investigation_notes: str | None = Field(default=None, max_length=5000)
    root_cause: str | None = Field(default=None, max_length=5000)
    metadata_update_required: bool | None = None


class IssueResolve(BaseModel):
    version: int = Field(ge=1)
    root_cause: str = Field(min_length=1, max_length=5000)
    resolution: str = Field(min_length=1, max_length=5000)
    metadata_update_required: bool = False
    close_request: bool = False


class IssueView(BaseModel):
    id: UUID
    request_id: UUID
    request_number: str
    request_title: str
    request_status: RequestStatus
    requested_asset_id: UUID | None
    asset_name: str | None
    reporter_id: UUID
    reporter_name: str
    assigned_steward_id: UUID | None
    assigned_steward_name: str | None
    category: str
    severity: str
    priority: str
    title: str
    description: str
    expected_result: str | None
    actual_result: str | None
    observed_at: datetime | None
    work_blocked: bool
    status: IssueStatus
    investigation_notes: str | None
    root_cause: str | None
    resolution: str | None
    metadata_update_required: bool
    resolved_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class IssueListResponse(BaseModel):
    items: list[IssueView]
    total: int
    page: int
    page_size: int


class MetadataProposalCreate(BaseModel):
    change_type: str = Field(min_length=1, max_length=80)
    current_value: dict[str, object] = Field(default_factory=dict)
    proposed_value: dict[str, object]
    justification: str = Field(min_length=1, max_length=5000)


class MetadataProposalView(BaseModel):
    id: UUID
    issue_id: UUID
    request_id: UUID
    requested_asset_id: UUID | None
    proposed_by_id: UUID
    proposed_by_name: str
    change_type: str
    target_fqn: str
    current_value: dict[str, object]
    proposed_value: dict[str, object]
    justification: str
    status: str
    review_comments: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class MetadataProposalListResponse(BaseModel):
    items: list[MetadataProposalView]
    total: int
    page: int
    page_size: int


class IssueAssigneeView(BaseModel):
    id: UUID
    display_name: str
    department: str


class IssueAttachmentCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)


class IssueAttachmentView(BaseModel):
    id: UUID
    filename: str
    mime_type: str
    size: int
    scan_status: str
    download_url: str
    created_at: datetime
