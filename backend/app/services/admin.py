from typing import Literal
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.models import AuditEvent, AuthSession, User, UserRoleAssignment
from app.models.enums import Role, RoleScopeType
from app.schemas.admin import (
    AdminApplicationConfig,
    AdminAuthenticationConfig,
    AdminConfigResponse,
    AdminEmailConfig,
    AdminIntegrationConfig,
    AdminRoleAssignment,
    AdminRoleUpdateRequest,
    AdminUserListResponse,
    AdminUserView,
)
from app.schemas.auth import AuthUser


class AdminOperationError(Exception):
    pass


def safe_admin_config(settings: Settings) -> AdminConfigResponse:
    sender = settings.smtp_from_email or ""
    sender_domain = sender.rsplit("@", 1)[1].lower() if "@" in sender else None
    if settings.smtp_use_ssl:
        transport: Literal["ssl", "starttls", "plaintext"] = "ssl"
    elif settings.smtp_starttls:
        transport = "starttls"
    else:
        transport = "plaintext"
    return AdminConfigResponse(
        authentication=AdminAuthenticationConfig(
            mock_enabled=settings.mock_auth_enabled and settings.is_development,
            local_enabled=settings.local_auth_enabled,
            oidc_enabled=settings.oidc_enabled,
            allowed_email_domains=settings.local_auth_allowed_domain_list,
            session_hours=settings.auth_session_hours,
            verification_hours=settings.email_verification_hours,
            password_reset_minutes=settings.password_reset_minutes,
            secure_cookie=settings.secure_auth_cookies,
        ),
        email=AdminEmailConfig(
            configured=bool(settings.smtp_host and settings.smtp_from_email),
            host=settings.smtp_host,
            port=settings.smtp_port,
            transport=transport,
            username_configured=bool(settings.smtp_username),
            password_configured=settings.smtp_password is not None,
            sender_domain=sender_domain,
        ),
        integrations=AdminIntegrationConfig(
            openmetadata_configured=bool(settings.openmetadata_base_url),
            openmetadata_mode="mock" if settings.openmetadata_mock_mode else "external",
            openmetadata_ssl_verified=settings.openmetadata_verify_ssl,
            openmetadata_token_configured=settings.openmetadata_api_token is not None,
            malware_scanner_mode=settings.malware_scanner_mode,
            malware_scanner_configured=bool(settings.malware_scanner_url),
        ),
        application=AdminApplicationConfig(
            environment=settings.app_env,
            api_docs_enabled=settings.api_docs_enabled,
            allowed_hosts=settings.allowed_host_list,
            cors_origins=settings.cors_origin_list,
            attachment_max_bytes=settings.attachment_max_bytes,
            attachment_url_ttl_seconds=settings.attachment_url_ttl_seconds,
        ),
    )


def list_admin_users(
    database: Session,
    search: str | None,
    page: int,
    page_size: int,
) -> AdminUserListResponse:
    filters = []
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.email.ilike(pattern),
                User.display_name.ilike(pattern),
                User.department.ilike(pattern),
            )
        )
    total = database.scalar(select(func.count()).select_from(User).where(*filters)) or 0
    users = list(
        database.scalars(
            select(User)
            .options(selectinload(User.role_assignments))
            .where(*filters)
            .order_by(User.display_name, User.email)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return AdminUserListResponse(
        items=[_user_view(user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
    )


def update_admin_user_roles(
    database: Session,
    user_id: UUID,
    payload: AdminRoleUpdateRequest,
    actor: AuthUser,
    correlation_id: str,
) -> AdminUserView | None:
    user = database.scalar(
        select(User)
        .options(selectinload(User.role_assignments))
        .where(User.id == user_id)
    )
    if user is None:
        return None
    role_order = list(Role)
    desired = sorted(payload.roles, key=role_order.index)
    active_before = [assignment for assignment in user.role_assignments if assignment.active]
    previous_roles = sorted({assignment.role.value for assignment in active_before})
    had_admin = any(assignment.role == Role.ADMIN for assignment in active_before)
    removing_admin = had_admin and Role.ADMIN not in desired
    if user.id == actor.id and removing_admin:
        raise AdminOperationError("You cannot remove your own administrator role")
    if removing_admin and _active_admin_count(database) <= 1:
        raise AdminOperationError("The last administrator role cannot be removed")

    global_assignments = {
        assignment.role: assignment
        for assignment in user.role_assignments
        if assignment.scope_type == RoleScopeType.GLOBAL and assignment.scope_value == ""
    }
    for assignment in user.role_assignments:
        assignment.active = False
    for role in desired:
        role_assignment = global_assignments.get(role)
        if role_assignment is None:
            role_assignment = UserRoleAssignment(
                user_id=user.id,
                role=role,
                scope_type=RoleScopeType.GLOBAL,
                scope_value="",
                source="ADMIN",
                active=True,
            )
            database.add(role_assignment)
            user.role_assignments.append(role_assignment)
        else:
            role_assignment.active = True
            role_assignment.source = "ADMIN"
    user.role = desired[0]
    database.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.active_role.not_in(desired),
        )
        .values(active_role=desired[0])
    )
    database.add(
        AuditEvent(
            actor_id=actor.id,
            action="USER_ROLES_UPDATED",
            entity_type="User",
            entity_id=str(user.id),
            previous_value_json={"roles": previous_roles},
            new_value_json={"roles": [role.value for role in desired]},
            correlation_id=correlation_id,
        )
    )
    database.commit()
    database.refresh(user)
    return _user_view(user)


def _active_admin_count(database: Session) -> int:
    return (
        database.scalar(
            select(func.count(func.distinct(UserRoleAssignment.user_id)))
            .join(User, User.id == UserRoleAssignment.user_id)
            .where(
                UserRoleAssignment.role == Role.ADMIN,
                UserRoleAssignment.active.is_(True),
                User.active.is_(True),
            )
        )
        or 0
    )


def _user_view(user: User) -> AdminUserView:
    assignments = sorted(
        (assignment for assignment in user.role_assignments if assignment.active),
        key=lambda assignment: assignment.role.value,
    )
    if user.external_id.startswith("local:"):
        auth_mode: Literal["mock", "oidc", "local"] = "local"
    elif user.external_id.startswith("mock:"):
        auth_mode = "mock"
    else:
        auth_mode = "oidc"
    return AdminUserView(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        department=user.department,
        active=user.active,
        email_verified=(
            user.email_verified_at is not None if auth_mode == "local" else True
        ),
        auth_mode=auth_mode,
        roles=[
            AdminRoleAssignment(role=assignment.role, source=assignment.source)
            for assignment in assignments
        ],
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
