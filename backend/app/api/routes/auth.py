from datetime import UTC, datetime
from typing import Annotated

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.api.dependencies import CurrentUser, require_same_origin
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models import AuditEvent
from app.schemas.auth import (
    ActiveRoleRequest,
    AuthConfig,
    AuthMessage,
    AuthUser,
    ForgotPasswordRequest,
    LocalLoginRequest,
    LocalRegisterRequest,
    LogoutResponse,
    MockLoginRequest,
    ResetPasswordRequest,
    TokenRequest,
)
from app.services.auth import (
    MOCK_USERS,
    build_database_auth_user,
    get_database_session,
    get_mock_user,
)
from app.services.local_auth import (
    LocalAuthError,
    SmtpEmailSender,
    confirm_email,
    login_local_user,
    register_local_user,
    request_password_reset,
    reset_password,
)
from app.services.oidc import OidcError, complete_login, start_login

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/config", response_model=AuthConfig)
def auth_config(settings: Annotated[Settings, Depends(get_settings)]) -> AuthConfig:
    return AuthConfig(
        mock_enabled=settings.mock_auth_enabled and settings.is_development,
        oidc_enabled=settings.oidc_enabled,
        local_enabled=settings.local_auth_enabled,
    )


@router.post("/register", response_model=AuthMessage, status_code=status.HTTP_202_ACCEPTED)
def register(
    payload: LocalRegisterRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthMessage:
    try:
        register_local_user(
            database,
            payload,
            settings,
            SmtpEmailSender(settings),
            request.state.correlation_id,
        )
    except LocalAuthError as exc:
        database.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return AuthMessage(message="If registration is accepted, a confirmation email will be sent")


@router.post("/email/confirm", response_model=AuthMessage)
def verify_email(
    payload: TokenRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthMessage:
    try:
        confirm_email(database, payload.token, settings, request.state.correlation_id)
    except LocalAuthError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return AuthMessage(message="Email confirmed")


@router.post("/login", response_model=AuthUser)
def local_login(
    payload: LocalLoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthUser:
    try:
        session_token, user = login_local_user(
            database,
            payload.email,
            payload.password,
            settings,
            request.state.correlation_id,
            request.client.host if request.client else None,
            request.headers.get("user-agent"),
        )
    except LocalAuthError as exc:
        database.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is invalid",
        ) from exc
    response.set_cookie(
        settings.auth_cookie_name,
        session_token,
        httponly=True,
        secure=settings.secure_auth_cookies,
        samesite="lax",
        max_age=settings.auth_session_hours * 60 * 60,
    )
    return user


@router.post("/password/forgot", response_model=AuthMessage, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthMessage:
    try:
        request_password_reset(
            database,
            payload.email,
            settings,
            SmtpEmailSender(settings),
            request.state.correlation_id,
        )
    except LocalAuthError:
        database.rollback()
    return AuthMessage(message="If the account exists, a reset email will be sent")


@router.post("/password/reset", response_model=AuthMessage)
def complete_password_reset(
    payload: ResetPasswordRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthMessage:
    try:
        reset_password(
            database,
            payload.token,
            payload.password,
            settings,
            request.state.correlation_id,
        )
    except LocalAuthError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return AuthMessage(message="Password reset completed")


@router.get("/me", response_model=AuthUser)
def get_me(user: CurrentUser) -> AuthUser:
    return user


@router.get("/mock-users", response_model=list[AuthUser])
def list_mock_users(settings: Annotated[Settings, Depends(get_settings)]) -> tuple[AuthUser, ...]:
    if not settings.mock_auth_enabled or not settings.is_development:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return MOCK_USERS


@router.post("/mock-login", response_model=AuthUser)
def mock_login(
    payload: MockLoginRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthUser:
    if not settings.mock_auth_enabled or not settings.is_development:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    user = get_mock_user(payload.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock user not found")
    response.set_cookie(
        settings.mock_auth_cookie_name,
        str(user.id),
        httponly=True,
        secure=settings.secure_auth_cookies,
        samesite="lax",
        max_age=settings.auth_session_hours * 60 * 60,
    )
    return user


@router.get("/oidc/login")
async def oidc_login(
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    if not settings.oidc_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="OIDC is not configured"
        )
    try:
        login = await start_login(settings, database)
    except (OidcError, httpx.HTTPError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity provider is unavailable",
        ) from exc
    response = RedirectResponse(login.authorization_url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        "autogov_oidc_state",
        login.state,
        httponly=True,
        secure=settings.secure_auth_cookies,
        samesite="lax",
        max_age=10 * 60,
    )
    return response


@router.get("/oidc/callback")
async def oidc_callback(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    code: Annotated[str | None, Query()] = None,
    state_value: Annotated[str | None, Query(alias="state")] = None,
    error: Annotated[str | None, Query()] = None,
) -> RedirectResponse:
    cookie_state = request.cookies.get("autogov_oidc_state")
    if error or not code or not state_value or not cookie_state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OIDC login failed")
    try:
        result = await complete_login(
            settings=settings,
            database=database,
            code=code,
            state=state_value,
            cookie_state=cookie_state,
            source_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            correlation_id=request.state.correlation_id,
        )
    except (OidcError, httpx.HTTPError, jwt.PyJWTError) as exc:
        database.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="OIDC login validation failed"
        ) from exc
    response = RedirectResponse(
        f"{settings.app_frontend_url}/dashboard", status_code=status.HTTP_302_FOUND
    )
    response.set_cookie(
        settings.auth_cookie_name,
        result.session_token,
        httponly=True,
        secure=settings.secure_auth_cookies,
        samesite="lax",
        max_age=settings.auth_session_hours * 60 * 60,
    )
    response.delete_cookie("autogov_oidc_state")
    return response


@router.post("/roles/activate", response_model=AuthUser)
def activate_role(
    payload: ActiveRoleRequest,
    request: Request,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> AuthUser:
    raw_token = request.cookies.get(settings.auth_cookie_name)
    auth_session = get_database_session(database, raw_token) if raw_token else None
    if auth_session is None or payload.role not in user.roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Role is not assigned")
    previous_role = auth_session.active_role
    auth_session.active_role = payload.role
    database.add(
        AuditEvent(
            actor_id=user.id,
            action="ROLE_ACTIVATED",
            entity_type="AuthSession",
            entity_id=str(auth_session.id),
            previous_value_json={"role": previous_role.value},
            new_value_json={"role": payload.role.value},
            source_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            correlation_id=request.state.correlation_id,
        )
    )
    database.commit()
    return build_database_auth_user(database, auth_session.user, payload.role)


@router.post("/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
    _same_origin: Annotated[None, Depends(require_same_origin)],
) -> JSONResponse:
    raw_token = request.cookies.get(settings.auth_cookie_name)
    auth_session = get_database_session(database, raw_token) if raw_token else None
    if auth_session is not None:
        auth_session.revoked_at = datetime.now(UTC)
        database.add(
            AuditEvent(
                actor_id=auth_session.user_id,
                action="LOGOUT",
                entity_type="AuthSession",
                entity_id=str(auth_session.id),
                previous_value_json={"active": True},
                new_value_json={"active": False},
                source_ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                correlation_id=request.state.correlation_id,
            )
        )
        database.commit()
    response = JSONResponse(LogoutResponse().model_dump())
    response.delete_cookie(settings.auth_cookie_name)
    response.delete_cookie(settings.mock_auth_cookie_name)
    response.delete_cookie("autogov_oidc_state")
    return response
