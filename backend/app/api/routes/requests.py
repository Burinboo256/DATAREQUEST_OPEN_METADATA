from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.api.routes.catalog import get_catalog_service
from app.database.session import get_db
from app.models.enums import RequestStatus
from app.schemas.auth import AuthUser
from app.schemas.requests import (
    RequestAssetSelection,
    RequestDetail,
    RequestDraftCreate,
    RequestDraftUpdate,
    RequestListResponse,
    RequestSubmit,
    ResolvedRequestAsset,
)
from app.schemas.workflow import RiskAssessment, WorkflowTransitionResponse
from app.services.authorization import REQUEST_CREATE, REQUEST_READ_ALL, REQUEST_READ_OWN
from app.services.catalog import CatalogCapabilityError, CatalogService, CatalogUnavailableError
from app.services.requests import (
    RequestConflictError,
    RequestNotFoundError,
    RequestValidationError,
    create_draft,
    list_requests,
    request_detail,
    update_draft,
)
from app.services.workflow import (
    ActionContext,
    WorkflowConflictError,
    WorkflowNotFoundError,
    WorkflowValidationError,
    cancel_workflow_request,
    preview_risk,
    resubmit_for_review,
    submit_for_review,
)

router = APIRouter(prefix="/requests", tags=["requests"])
RequestCreator = Annotated[AuthUser, Depends(require_permission(REQUEST_CREATE))]


async def _resolve_assets(
    selections: list[RequestAssetSelection], service: CatalogService
) -> list[ResolvedRequestAsset]:
    if len({item.entity_id for item in selections}) != len(selections):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A catalog asset can be selected only once",
        )
    resolved = []
    try:
        for selection in selections:
            detail = await service.detail(selection.entity_type, selection.entity_id)
            resolved.append(
                ResolvedRequestAsset(
                    **selection.model_dump(),
                    fully_qualified_name=detail.fully_qualified_name,
                    display_name=detail.display_name,
                    description=detail.description,
                    owners=[item.model_dump() for item in detail.owners],
                    domains=[item.model_dump() for item in detail.domains],
                    tags=[item.model_dump() for item in detail.tags],
                    quality=detail.quality.model_dump(),
                )
            )
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog is temporarily unavailable",
        ) from exc
    except CatalogCapabilityError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return resolved


def _request_error(exc: Exception) -> HTTPException:
    if isinstance(exc, RequestNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    if isinstance(exc, RequestConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


def _action_context(request: Request) -> ActionContext:
    return ActionContext(
        correlation_id=request.state.correlation_id,
        idempotency_key=request.headers.get("Idempotency-Key"),
        source_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


def _workflow_error_status(exc: Exception) -> int:
    if isinstance(exc, WorkflowNotFoundError):
        return status.HTTP_404_NOT_FOUND
    if isinstance(exc, WorkflowConflictError):
        return status.HTTP_409_CONFLICT
    return status.HTTP_422_UNPROCESSABLE_ENTITY


@router.get("", response_model=RequestListResponse)
def get_requests(
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    request_status: Annotated[RequestStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RequestListResponse:
    if REQUEST_READ_OWN not in user.permissions and "requests:read_all" not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    return list_requests(database, user, request_status, page, page_size)


@router.post("", response_model=RequestDetail, status_code=status.HTTP_201_CREATED)
async def post_request(
    payload: RequestDraftCreate,
    request: Request,
    user: RequestCreator,
    database: Annotated[Session, Depends(get_db)],
    catalog: Annotated[CatalogService, Depends(get_catalog_service)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> RequestDetail:
    assets = await _resolve_assets(payload.assets, catalog)
    record = create_draft(database, payload, assets, user, request.state.correlation_id)
    return request_detail(database, record.id, user)


@router.get("/{request_id}", response_model=RequestDetail)
def get_request(
    request_id: UUID,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
) -> RequestDetail:
    if REQUEST_READ_OWN not in user.permissions and REQUEST_READ_ALL not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    try:
        return request_detail(database, request_id, user)
    except RequestNotFoundError as exc:
        raise _request_error(exc) from exc


@router.patch("/{request_id}", response_model=RequestDetail)
async def patch_request(
    request_id: UUID,
    payload: RequestDraftUpdate,
    request: Request,
    user: RequestCreator,
    database: Annotated[Session, Depends(get_db)],
    catalog: Annotated[CatalogService, Depends(get_catalog_service)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> RequestDetail:
    assets = await _resolve_assets(payload.assets, catalog) if payload.assets is not None else None
    try:
        record = update_draft(
            database, request_id, payload, assets, user, request.state.correlation_id
        )
        return request_detail(database, record.id, user)
    except (RequestNotFoundError, RequestConflictError, RequestValidationError) as exc:
        database.rollback()
        raise _request_error(exc) from exc


@router.get("/{request_id}/risk", response_model=RiskAssessment)
def get_request_risk(
    request_id: UUID,
    user: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
) -> RiskAssessment:
    if REQUEST_READ_OWN not in user.permissions and REQUEST_READ_ALL not in user.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    try:
        return preview_risk(database, request_id, user)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
        ) from exc


@router.post("/{request_id}/submit", response_model=WorkflowTransitionResponse)
def post_submit(
    request_id: UUID,
    payload: RequestSubmit,
    request: Request,
    user: RequestCreator,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return submit_for_review(
            database, request_id, payload.version, user, _action_context(request)
        )
    except (WorkflowNotFoundError, WorkflowConflictError, WorkflowValidationError) as exc:
        database.rollback()
        raise HTTPException(status_code=_workflow_error_status(exc), detail=str(exc)) from exc


@router.post("/{request_id}/resubmit", response_model=WorkflowTransitionResponse)
def post_resubmit(
    request_id: UUID,
    payload: RequestSubmit,
    request: Request,
    user: RequestCreator,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return resubmit_for_review(
            database, request_id, payload.version, user, _action_context(request)
        )
    except (WorkflowNotFoundError, WorkflowConflictError, WorkflowValidationError) as exc:
        database.rollback()
        raise HTTPException(status_code=_workflow_error_status(exc), detail=str(exc)) from exc


@router.post("/{request_id}/cancel", response_model=WorkflowTransitionResponse)
def post_cancel(
    request_id: UUID,
    request: Request,
    user: RequestCreator,
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> WorkflowTransitionResponse:
    try:
        return cancel_workflow_request(database, request_id, user, _action_context(request))
    except (WorkflowNotFoundError, WorkflowConflictError) as exc:
        database.rollback()
        raise HTTPException(status_code=_workflow_error_status(exc), detail=str(exc)) from exc
