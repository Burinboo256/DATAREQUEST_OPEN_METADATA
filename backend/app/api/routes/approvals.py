from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.database.session import get_db
from app.schemas.approvals import ApprovalDetail, ApprovalListResponse
from app.schemas.auth import AuthUser
from app.schemas.workflow import (
    ReassignApprovalRequest,
    WorkflowActionRequest,
    WorkflowTransitionResponse,
)
from app.services.approvals import (
    ApprovalConflictError,
    ApprovalNotFoundError,
    ApprovalValidationError,
    approval_detail,
    approve,
    list_approvals,
    reassign,
    reject,
    request_information,
)
from app.services.authorization import REQUEST_REVIEW
from app.services.workflow import ActionContext

router = APIRouter(prefix="/approvals", tags=["approvals"])
ReviewUser = Annotated[AuthUser, Depends(require_permission(REQUEST_REVIEW))]


def _context(request: Request) -> ActionContext:
    return ActionContext(
        correlation_id=request.state.correlation_id,
        idempotency_key=request.headers.get("Idempotency-Key"),
        source_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, ApprovalNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    if isinstance(exc, ApprovalConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get("", response_model=ApprovalListResponse)
def get_approvals(
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    approval_status: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ApprovalListResponse:
    if REQUEST_REVIEW not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    return list_approvals(database, user, approval_status, page, page_size)


@router.get("/{approval_id}", response_model=ApprovalDetail)
def get_approval(
    approval_id: UUID,
    user: ReviewUser,
    database: Annotated[Session, Depends(get_db)],
) -> ApprovalDetail:
    try:
        return approval_detail(database, approval_id, user)
    except ApprovalNotFoundError as exc:
        raise _error(exc) from exc


@router.post("/{approval_id}/approve", response_model=WorkflowTransitionResponse)
def approve_request(
    approval_id: UUID,
    payload: WorkflowActionRequest,
    request: Request,
    user: ReviewUser,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return approve(database, approval_id, payload, user, _context(request))
    except (ApprovalNotFoundError, ApprovalConflictError, ApprovalValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post("/{approval_id}/reject", response_model=WorkflowTransitionResponse)
def reject_request(
    approval_id: UUID,
    payload: WorkflowActionRequest,
    request: Request,
    user: ReviewUser,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return reject(database, approval_id, payload, user, _context(request))
    except (ApprovalNotFoundError, ApprovalConflictError, ApprovalValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post("/{approval_id}/request-information", response_model=WorkflowTransitionResponse)
def request_more_information(
    approval_id: UUID,
    payload: WorkflowActionRequest,
    request: Request,
    user: ReviewUser,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return request_information(database, approval_id, payload, user, _context(request))
    except (ApprovalNotFoundError, ApprovalConflictError, ApprovalValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc


@router.post("/{approval_id}/reassign", response_model=WorkflowTransitionResponse)
def reassign_approval(
    approval_id: UUID,
    payload: ReassignApprovalRequest,
    request: Request,
    user: ReviewUser,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return reassign(database, approval_id, payload, user, _context(request))
    except (ApprovalNotFoundError, ApprovalConflictError, ApprovalValidationError) as exc:
        database.rollback()
        raise _error(exc) from exc
