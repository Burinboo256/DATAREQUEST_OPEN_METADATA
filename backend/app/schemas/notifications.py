from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class NotificationView(BaseModel):
    id: UUID
    request_id: UUID | None
    type: str
    title: str
    message: str
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationView]
    total: int
    unread: int
    page: int
    page_size: int


class NotificationReadResponse(BaseModel):
    id: UUID
    read: bool

