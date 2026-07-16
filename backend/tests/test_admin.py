from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import AuditEvent, AuthSession, User, UserRoleAssignment
from app.models.enums import Role, RoleScopeType
from app.schemas.admin import AdminRoleUpdateRequest
from app.schemas.auth import AuthUser, RoleAssignmentView
from app.services.admin import (
    AdminOperationError,
    safe_admin_config,
    update_admin_user_roles,
)


def add_user(database: Session, suffix: str, role: Role) -> User:
    user = User(
        external_id=f"local:{suffix}",
        email=f"{suffix}@example.org",
        display_name=suffix.title(),
        department="Data Office",
        role=role,
        active=True,
        email_verified_at=datetime.now(UTC),
    )
    database.add(user)
    database.flush()
    database.add(
        UserRoleAssignment(
            user_id=user.id,
            role=role,
            scope_type=RoleScopeType.GLOBAL,
            scope_value="",
            source="LOCAL",
            active=True,
        )
    )
    database.flush()
    return user


def actor_for(user: User) -> AuthUser:
    return AuthUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        department=user.department,
        role=Role.ADMIN,
        roles=[Role.ADMIN],
        role_scopes=[
            RoleAssignmentView(
                role=Role.ADMIN,
                scope_type=RoleScopeType.GLOBAL,
                scope_value="",
            )
        ],
        permissions=["admin:manage"],
        auth_mode="local",
    )


def test_admin_config_never_serializes_secret_values() -> None:
    settings = Settings(
        smtp_password="smtp-secret-value",
        oidc_client_secret="oidc-secret-value",
        openmetadata_api_token="metadata-secret-value",
        smtp_host="smtp.gmail.com",
        smtp_from_email="autogov@example.org",
    )
    serialized = safe_admin_config(settings).model_dump_json()
    assert "smtp-secret-value" not in serialized
    assert "oidc-secret-value" not in serialized
    assert "metadata-secret-value" not in serialized
    assert '"password_configured":true' in serialized


def test_admin_updates_roles_reconciles_sessions_and_writes_audit() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        admin = add_user(database, "admin", Role.ADMIN)
        target = add_user(database, "target", Role.REQUESTER)
        database.add(
            AuthSession(
                user_id=target.id,
                token_hash="a" * 64,
                active_role=Role.REQUESTER,
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                last_seen_at=datetime.now(UTC),
            )
        )
        database.commit()

        updated = update_admin_user_roles(
            database,
            target.id,
            AdminRoleUpdateRequest(roles=[Role.DATA_STEWARD, Role.AUDITOR]),
            actor_for(admin),
            "admin-correlation",
        )
        assert updated is not None
        assert [assignment.role for assignment in updated.roles] == [
            Role.AUDITOR,
            Role.DATA_STEWARD,
        ]
        assert all(assignment.source == "ADMIN" for assignment in updated.roles)
        session = database.scalar(select(AuthSession).where(AuthSession.user_id == target.id))
        assert session is not None and session.active_role == Role.DATA_STEWARD
        audit = database.scalar(select(AuditEvent).where(AuditEvent.action == "USER_ROLES_UPDATED"))
        assert audit is not None
        assert audit.new_value_json == {"roles": ["DATA_STEWARD", "AUDITOR"]}


def test_admin_cannot_remove_own_admin_role() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        admin = add_user(database, "admin", Role.ADMIN)
        database.commit()
        with pytest.raises(AdminOperationError, match="own administrator"):
            update_admin_user_roles(
                database,
                admin.id,
                AdminRoleUpdateRequest(roles=[Role.REQUESTER]),
                actor_for(admin),
                "admin-correlation",
            )


def test_admin_api_requires_permission_and_updates_database_roles() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    database = Session(engine)
    admin = User(
        id=UUID("10000000-0000-0000-0000-000000000006"),
        external_id="mock:admin@autogov.local",
        email="admin@autogov.local",
        display_name="Admin",
        department="IT",
        role=Role.ADMIN,
        active=True,
    )
    target = add_user(database, "api-target", Role.REQUESTER)
    database.add(admin)
    database.flush()
    database.add(
        UserRoleAssignment(
            user_id=admin.id,
            role=Role.ADMIN,
            scope_type=RoleScopeType.GLOBAL,
            scope_value="",
            source="MOCK",
            active=True,
        )
    )
    database.commit()

    def override_database() -> Generator[Session, None, None]:
        yield database

    app.dependency_overrides[get_db] = override_database
    try:
        with TestClient(app) as client:
            requester_login = client.post(
                "/api/auth/mock-login",
                json={"user_id": "10000000-0000-0000-0000-000000000001"},
            )
            assert requester_login.status_code == 200
            assert client.get("/api/admin/config").status_code == 403

            admin_login = client.post(
                "/api/auth/mock-login",
                json={"user_id": str(admin.id)},
            )
            assert admin_login.status_code == 200
            assert client.get("/api/admin/config").status_code == 200
            users = client.get("/api/admin/users?search=api-target")
            assert users.status_code == 200
            assert users.json()["total"] == 1

            updated = client.put(
                f"/api/admin/users/{target.id}/roles",
                json={"roles": ["DATA_OWNER", "AUDITOR"]},
            )
            assert updated.status_code == 200
            assert {item["role"] for item in updated.json()["roles"]} == {
                "DATA_OWNER",
                "AUDITOR",
            }
    finally:
        app.dependency_overrides.clear()
        database.close()
