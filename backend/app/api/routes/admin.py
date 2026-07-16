from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_permission, require_same_origin
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.admin import (
    AdminConfigResponse,
    AdminRoleUpdateRequest,
    AdminUserListResponse,
    AdminUserView,
)
from app.services.admin import (
    AdminOperationError,
    list_admin_users,
    safe_admin_config,
    update_admin_user_roles,
)
from app.services.authorization import ADMIN_MANAGE

router = APIRouter(prefix="/admin", tags=["administration"])


@router.get("/config", response_model=AdminConfigResponse)
def get_admin_config(
    settings: Annotated[Settings, Depends(get_settings)],
    _permission: Annotated[None, Depends(require_permission(ADMIN_MANAGE))],
) -> AdminConfigResponse:
    return safe_admin_config(settings)


@router.get("/users", response_model=AdminUserListResponse)
def get_admin_users(
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(ADMIN_MANAGE))],
    search: Annotated[str | None, Query(max_length=255)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminUserListResponse:
    return list_admin_users(database, search, page, page_size)


@router.put("/users/{user_id}/roles", response_model=AdminUserView)
def put_admin_user_roles(
    user_id: UUID,
    payload: AdminRoleUpdateRequest,
    request: Request,
    actor: CurrentUser,
    database: Annotated[Session, Depends(get_db)],
    _permission: Annotated[None, Depends(require_permission(ADMIN_MANAGE))],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AdminUserView:
    try:
        result = update_admin_user_roles(
            database,
            user_id,
            payload,
            actor,
            request.state.correlation_id,
        )
    except AdminOperationError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return result
