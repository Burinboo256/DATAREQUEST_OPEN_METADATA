import uuid
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Notification
from app.schemas.notifications import (
    NotificationListResponse,
    NotificationReadResponse,
    NotificationView,
)


class NotificationProvider(Protocol):
    def send_in_app(
        self,
        user_id: uuid.UUID,
        request_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
    ) -> None: ...

    def send_email(self, user_id: uuid.UUID, title: str, message: str) -> None: ...

    def send_chat_message(self, user_id: uuid.UUID, message: str) -> None: ...


class DatabaseNotificationProvider:
    def __init__(self, database: Session) -> None:
        self.database = database

    def send_in_app(
        self,
        user_id: uuid.UUID,
        request_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
    ) -> None:
        self.database.add(
            Notification(
                user_id=user_id,
                request_id=request_id,
                type=notification_type,
                title=title,
                message=message,
            )
        )

    def send_email(self, user_id: uuid.UUID, title: str, message: str) -> None:
        MockExternalNotificationProvider().send_email(user_id, title, message)

    def send_chat_message(self, user_id: uuid.UUID, message: str) -> None:
        MockExternalNotificationProvider().send_chat_message(user_id, message)


class MockExternalNotificationProvider:
    def send_in_app(
        self,
        user_id: uuid.UUID,
        request_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
    ) -> None:
        return None

    def send_email(self, user_id: uuid.UUID, title: str, message: str) -> None:
        return None

    def send_chat_message(self, user_id: uuid.UUID, message: str) -> None:
        return None


def list_notifications(
    database: Session, user_id: uuid.UUID, page: int, page_size: int
) -> NotificationListResponse:
    base_filter = Notification.user_id == user_id
    total = int(
        database.scalar(select(func.count()).select_from(Notification).where(base_filter)) or 0
    )
    unread = int(
        database.scalar(
            select(func.count())
            .select_from(Notification)
            .where(base_filter, Notification.read_at.is_(None))
        )
        or 0
    )
    records = list(
        database.scalars(
            select(Notification)
            .where(base_filter)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return NotificationListResponse(
        items=[_view(record) for record in records],
        total=total,
        unread=unread,
        page=page,
        page_size=page_size,
    )


def mark_notification_read(
    database: Session, notification_id: uuid.UUID, user_id: uuid.UUID
) -> NotificationReadResponse | None:
    record = database.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user_id
        )
    )
    if record is None:
        return None
    if record.read_at is None:
        record.read_at = datetime.now(UTC)
        database.commit()
    return NotificationReadResponse(id=record.id, read=True)


def _view(record: Notification) -> NotificationView:
    return NotificationView(
        id=record.id,
        request_id=record.request_id,
        type=record.type,
        title=record.title,
        message=record.message,
        read_at=record.read_at,
        created_at=record.created_at,
    )

