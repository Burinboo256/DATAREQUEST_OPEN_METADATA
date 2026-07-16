from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.database.session import get_db
from app.schemas.auth import AuthUser
from app.schemas.provisioning import (
    DeliveryConfirmationRequest,
    ProvisioningCompleteRequest,
    ProvisioningDeliverRequest,
    ProvisioningListResponse,
    ProvisioningTaskUpdate,
    ProvisioningTaskView,
    ProvisioningTransitionResponse,
)
from app.services.authorization import PROVISIONING_MANAGE, REQUEST_READ_OWN
from app.services.provisioning import (
    ProvisioningConflictError,
    ProvisioningNotFoundError,
    ProvisioningValidationError,
    complete_task,
    confirm_receipt,
    deliver_task,
    list_tasks,
    task_detail,
    update_task,
)
from app.services.workflow import ActionContext

router = APIRouter(prefix="/provisioning", tags=["provisioning"])
receipt_router = APIRouter(prefix="/requests", tags=["provisioning"])
Provisioner = Annotated[AuthUser, Depends(require_permission(PROVISIONING_MANAGE))]


def _context(request: Request) -> ActionContext:
    return ActionContext(
        correlation_id=request.state.correlation_id,
        idempotency_key=request.headers.get("Idempotency-Key"),
        source_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProvisioningNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Provisioning task not found"
        )
    if isinstance(exc, ProvisioningConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get("", response_model=ProvisioningListResponse)
def get_tasks(
    user: Provisioner,
    database: Annotated[Session, Depends(get_db)],
    task_status: Annotated[str | None, Query(alias="status", max_length=40)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ProvisioningListResponse:
    return list_tasks(database, user, task_status, page, page_size)


@router.get("/{task_id}", response_model=ProvisioningTaskView)
def get_task(
    task_id: UUID,
    user: Provisioner,
    database: Annotated[Session, Depends(get_db)],
) -> ProvisioningTaskView:
    try:
        return task_detail(database, task_id, user)
    except ProvisioningNotFoundError as exc:
        raise _error(exc) from exc


@router.patch("/{task_id}", response_model=ProvisioningTaskView)
def patch_task(
    task_id: UUID,
    payload: ProvisioningTaskUpdate,
    request: Request,
    user: Provisioner,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> ProvisioningTaskView:
    try:
        return update_task(database, task_id, payload, user, _context(request))
    except (
        ProvisioningNotFoundError,
        ProvisioningConflictError,
        ProvisioningValidationError,
    ) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post("/{task_id}/complete", response_model=ProvisioningTransitionResponse)
def complete_provisioning(
    task_id: UUID,
    payload: ProvisioningCompleteRequest,
    request: Request,
    user: Provisioner,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> ProvisioningTransitionResponse:
    try:
        return complete_task(database, task_id, payload, user, _context(request))
    except (
        ProvisioningNotFoundError,
        ProvisioningConflictError,
        ProvisioningValidationError,
    ) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post("/{task_id}/deliver", response_model=ProvisioningTransitionResponse)
def deliver_provisioning(
    task_id: UUID,
    payload: ProvisioningDeliverRequest,
    request: Request,
    user: Provisioner,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> ProvisioningTransitionResponse:
    try:
        return deliver_task(database, task_id, payload, user, _context(request))
    except (
        ProvisioningNotFoundError,
        ProvisioningConflictError,
        ProvisioningValidationError,
    ) as exc:
        database.rollback()
        raise _error(exc) from exc


@receipt_router.post(
    "/{request_id}/confirm-receipt", response_model=ProvisioningTransitionResponse
)
def confirm_request_receipt(
    request_id: UUID,
    payload: DeliveryConfirmationRequest,
    request: Request,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> ProvisioningTransitionResponse:
    if REQUEST_READ_OWN not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    try:
        return confirm_receipt(
            database, request_id, payload.version, user, _context(request)
        )
    except (ProvisioningNotFoundError, ProvisioningConflictError) as exc:
        database.rollback()
        raise _error(exc) from exc
