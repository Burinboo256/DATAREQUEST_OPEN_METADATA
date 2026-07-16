from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.database.session import get_db
from app.schemas.policies import (
    PolicyDraftCreate,
    PolicyDraftUpdate,
    PolicyPublishRequest,
    PolicySimulationRequest,
    PolicySimulationResponse,
    PolicyVersionListResponse,
    PolicyVersionView,
)
from app.services.authorization import POLICY_MANAGE, POLICY_PUBLISH, POLICY_READ
from app.services.policies import (
    PolicyConflictError,
    PolicyNotFoundError,
    PolicyValidationError,
    create_policy_draft,
    get_policy_version,
    list_policy_versions,
    publish_policy,
    rollback_policy,
    simulate_policy,
    update_policy_draft,
)

router = APIRouter(prefix="/admin/policies", tags=["policy administration"])


@router.get("", response_model=PolicyVersionListResponse)
def get_policy_versions(
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_READ))],
) -> PolicyVersionListResponse:
    return list_policy_versions(database)


@router.post("", response_model=PolicyVersionView, status_code=status.HTTP_201_CREATED)
def post_policy_draft(
    payload: PolicyDraftCreate,
    request: Request,
    actor: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_MANAGE))],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> PolicyVersionView:
    try:
        return create_policy_draft(
            database, payload, actor, request.state.correlation_id
        )
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{policy_id}", response_model=PolicyVersionView)
def get_policy_detail(
    policy_id: UUID,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_READ))],
) -> PolicyVersionView:
    try:
        return get_policy_version(database, policy_id)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/{policy_id}", response_model=PolicyVersionView)
def put_policy_draft(
    policy_id: UUID,
    payload: PolicyDraftUpdate,
    request: Request,
    actor: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_MANAGE))],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> PolicyVersionView:
    try:
        return update_policy_draft(
            database, policy_id, payload, actor, request.state.correlation_id
        )
    except PolicyNotFoundError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PolicyConflictError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/{policy_id}/simulate", response_model=PolicySimulationResponse)
def post_policy_simulation(
    policy_id: UUID,
    payload: PolicySimulationRequest,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_READ))],
) -> PolicySimulationResponse:
    try:
        return simulate_policy(database, policy_id, payload.request_id)
    except PolicyNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{policy_id}/publish", response_model=PolicyVersionView)
def post_policy_publish(
    policy_id: UUID,
    payload: PolicyPublishRequest,
    request: Request,
    actor: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_PUBLISH))],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> PolicyVersionView:
    try:
        return publish_policy(
            database,
            policy_id,
            payload.lock_version,
            actor,
            request.state.correlation_id,
        )
    except PolicyNotFoundError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PolicyConflictError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except PolicyValidationError as exc:
        database.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.post("/{policy_id}/rollback", response_model=PolicyVersionView)
def post_policy_rollback(
    policy_id: UUID,
    request: Request,
    actor: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(POLICY_PUBLISH))],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> PolicyVersionView:
    try:
        return rollback_policy(database, policy_id, actor, request.state.correlation_id)
    except PolicyNotFoundError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PolicyValidationError as exc:
        database.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
