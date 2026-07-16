from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import AuthSession, User, UserRoleAssignment
from app.models.enums import Role, RoleScopeType
from app.services.auth import build_database_auth_user, get_database_session, hash_token
from app.services.authorization import ADMIN_MANAGE, AUDIT_READ, permissions_for_role


def test_database_session_supports_multiple_roles_without_storing_raw_token() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    raw_token = "session-token-visible-only-to-the-browser"

    with Session(engine) as database:
        user = User(
            external_id="oidc:issuer:subject",
            email="admin@example.org",
            display_name="Test Admin",
            department="Data Office",
            role=Role.ADMIN,
        )
        database.add(user)
        database.flush()
        database.add_all(
            [
                UserRoleAssignment(
                    user_id=user.id,
                    role=role,
                    scope_type=RoleScopeType.GLOBAL,
                    scope_value="",
                    source="OIDC",
                )
                for role in (Role.ADMIN, Role.AUDITOR)
            ]
        )
        database.add(
            AuthSession(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                active_role=Role.AUDITOR,
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                last_seen_at=datetime.now(UTC),
            )
        )
        database.commit()

        auth_session = get_database_session(database, raw_token)
        assert auth_session is not None
        assert auth_session.token_hash != raw_token
        auth_user = build_database_auth_user(database, auth_session.user, Role.AUDITOR)
        assert auth_user.roles == [Role.ADMIN, Role.AUDITOR]
        assert AUDIT_READ in auth_user.permissions
        assert ADMIN_MANAGE not in auth_user.permissions


def test_admin_permission_set_is_distinct_from_auditor() -> None:
    assert ADMIN_MANAGE in permissions_for_role(Role.ADMIN)
    assert ADMIN_MANAGE not in permissions_for_role(Role.AUDITOR)
