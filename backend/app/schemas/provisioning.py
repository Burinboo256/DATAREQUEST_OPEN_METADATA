from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.models.enums import RequestStatus

ProvisioningStatus = Literal[
    "TODO", "IN_PROGRESS", "BLOCKED", "READY", "DELIVERED", "FAILED", "CANCELLED"
]


class ProvisioningTaskUpdate(BaseModel):
    version: int = Field(ge=1)
    assignee_id: UUID | None = None
    task_type: str | None = Field(default=None, max_length=80)
    status: ProvisioningStatus | None = None
    delivery_method: str | None = Field(default=None, max_length=80)
    delivery_location: str | None = Field(default=None, max_length=512)
    access_start_at: datetime | None = None
    access_expires_at: datetime | None = None
    technical_conditions: str | None = Field(default=None, max_length=5000)
    delivery_config: dict[str, object] | None = None
    blocked_reason: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_dates(self) -> "ProvisioningTaskUpdate":
        if (
            self.access_start_at
            and self.access_expires_at
            and self.access_start_at >= self.access_expires_at
        ):
            raise ValueError("access_start_at must be before access_expires_at")
        if self.status == "BLOCKED" and not self.blocked_reason:
            raise ValueError("blocked_reason is required when blocking provisioning")
        return self


class ProvisioningCompleteRequest(BaseModel):
    version: int = Field(ge=1)
    validation_result: str = Field(min_length=1, max_length=5000)
    completion_evidence: str = Field(min_length=1, max_length=5000)
    completion_notes: str | None = Field(default=None, max_length=5000)


class ProvisioningDeliverRequest(BaseModel):
    version: int = Field(ge=1)
    delivery_location: str = Field(min_length=1, max_length=512)
    completion_evidence: str = Field(min_length=1, max_length=5000)
    completion_notes: str | None = Field(default=None, max_length=5000)


class ProvisioningTaskView(BaseModel):
    id: UUID
    request_id: UUID
    request_number: str
    request_title: str
    requester_name: str
    assignee_id: UUID | None
    assignee_name: str | None
    task_type: str
    status: ProvisioningStatus
    request_status: RequestStatus
    delivery_method: str | None
    delivery_location: str | None
    access_start_at: datetime | None
    access_expires_at: datetime | None
    technical_conditions: str | None
    delivery_config: dict[str, object]
    validation_result: str | None
    completion_evidence: str | None
    blocked_reason: str | None
    completion_notes: str | None
    completed_at: datetime | None
    delivered_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class ProvisioningListResponse(BaseModel):
    items: list[ProvisioningTaskView]
    total: int
    page: int
    page_size: int


class DeliveryConfirmationRequest(BaseModel):
    version: int = Field(ge=1)


class ProvisioningTransitionResponse(BaseModel):
    task_id: UUID
    request_id: UUID
    request_status: RequestStatus
    task_status: ProvisioningStatus
    request_version: int
    task_version: int
    message: str
