from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlparse
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models import AuditEvent
from app.schemas.auth import AuthUser
from app.services.auth import (
    MOCK_USERS,
    build_database_auth_user,
    get_database_session,
    get_mock_user,
)


def current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
) -> AuthUser:
    session_token = request.cookies.get(settings.auth_cookie_name)
    if session_token:
        auth_session = get_database_session(database, session_token)
        if auth_session is not None and auth_session.user.active:
            now = datetime.now(UTC)
            last_seen = auth_session.last_seen_at
            if last_seen.tzinfo is None:
                last_seen = last_seen.replace(tzinfo=UTC)
            if (now - last_seen).total_seconds() >= settings.auth_session_touch_interval_seconds:
                auth_session.last_seen_at = now
                database.commit()
            return build_database_auth_user(database, auth_session.user, auth_session.active_role)

    if settings.mock_auth_enabled and settings.is_development:
        mock_cookie = request.cookies.get(settings.mock_auth_cookie_name)
        if mock_cookie:
            try:
                mock_user = get_mock_user(UUID(mock_cookie))
            except ValueError:
                mock_user = None
            if mock_user is not None:
                return mock_user
        if not settings.local_auth_enabled and not settings.oidc_enabled:
            return MOCK_USERS[0]
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")


CurrentUser = Annotated[AuthUser, Depends(current_user)]


def require_permission(permission: str) -> Callable[..., AuthUser]:
    def dependency(
        request: Request,
        user: CurrentUser,
        database: Annotated[Session, Depends(get_db)],
    ) -> AuthUser:
        if permission in user.permissions:
            return user
        database.add(
            AuditEvent(
                actor_id=user.id,
                action="AUTHORIZATION_DENIED",
                entity_type="Permission",
                entity_id=permission,
                previous_value_json={},
                new_value_json={"active_role": user.role.value},
                source_ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                correlation_id=request.state.correlation_id,
            )
        )
        database.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    return dependency


def require_same_origin(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    fetch_site = request.headers.get("sec-fetch-site", "").lower()
    if fetch_site == "cross-site":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")
    if origin:
        candidate = origin.rstrip("/")
    elif referer:
        parsed = urlparse(referer)
        candidate = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else ""
    elif settings.is_development:
        return
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin required")
    if candidate != settings.app_frontend_url:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")
