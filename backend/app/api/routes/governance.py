from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.database.session import get_db
from app.schemas.audit import AuditListResponse
from app.schemas.dashboard import GovernanceMetrics
from app.schemas.notifications import NotificationListResponse, NotificationReadResponse
from app.services.audit import export_audit_csv, list_audit_events
from app.services.authorization import AUDIT_READ, GOVERNANCE_READ
from app.services.dashboard import governance_metrics
from app.services.notifications import list_notifications, mark_notification_read

router = APIRouter(tags=["governance"])


@router.get("/dashboard/metrics", response_model=GovernanceMetrics)
def get_governance_metrics(
    _user: Annotated[None, Depends(require_permission(GOVERNANCE_READ))],
    database: Annotated[Session, Depends(get_db)],
) -> GovernanceMetrics:
    return governance_metrics(database)


@router.get("/audit", response_model=AuditListResponse)
def get_audit(
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(AUDIT_READ))],
    request_id: UUID | None = None,
    action: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditListResponse:
    del user
    return list_audit_events(database, request_id, action, page, page_size)


@router.get("/audit/export")
def export_audit(
    _user: Annotated[None, Depends(require_permission(AUDIT_READ))],
    database: Annotated[Session, Depends(get_db)],
    request_id: UUID | None = None,
    action: Annotated[str | None, Query(max_length=100)] = None,
) -> Response:
    content = export_audit_csv(database, request_id, action)
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sidatareq-audit.csv"},
    )


@router.get("/notifications", response_model=NotificationListResponse)
def get_notifications(
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> NotificationListResponse:
    return list_notifications(database, user.id, page, page_size)


@router.post("/notifications/{notification_id}/read", response_model=NotificationReadResponse)
def read_notification(
    notification_id: UUID,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> NotificationReadResponse:
    result = mark_notification_read(database, notification_id, user.id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    return result
