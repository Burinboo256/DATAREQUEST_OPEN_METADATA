import hashlib
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuthSession, User, UserRoleAssignment
from app.models.enums import Role, RoleScopeType
from app.schemas.auth import AuthUser, RoleAssignmentView
from app.services.authorization import permissions_for_role


def _mock_user(
    user_id: str,
    email: str,
    display_name: str,
    department: str,
    role: Role,
) -> AuthUser:
    return AuthUser(
        id=UUID(user_id),
        email=email,
        display_name=display_name,
        department=department,
        role=role,
        roles=[role],
        role_scopes=[
            RoleAssignmentView(role=role, scope_type=RoleScopeType.GLOBAL, scope_value="")
        ],
        permissions=permissions_for_role(role),
        auth_mode="mock",
    )


MOCK_USERS = (
    _mock_user(
        "10000000-0000-0000-0000-000000000001",
        "requester@autogov.local",
        "กิตติยา ผู้ขอข้อมูล",
        "ศูนย์วิเคราะห์ข้อมูล",
        Role.REQUESTER,
    ),
    _mock_user(
        "10000000-0000-0000-0000-000000000002",
        "owner@autogov.local",
        "นพดล เจ้าของข้อมูล",
        "งานข้อมูลคลินิก",
        Role.DATA_OWNER,
    ),
    _mock_user(
        "10000000-0000-0000-0000-000000000003",
        "steward@autogov.local",
        "พิมพ์ชนก Data Steward",
        "ธรรมาภิบาลข้อมูล",
        Role.DATA_STEWARD,
    ),
    _mock_user(
        "10000000-0000-0000-0000-000000000004",
        "it@autogov.local",
        "ธนกร ผู้จัดเตรียมข้อมูล",
        "เทคโนโลยีสารสนเทศ",
        Role.IT_PROVISIONER,
    ),
    _mock_user(
        "10000000-0000-0000-0000-000000000005",
        "security@autogov.local",
        "วิภา ผู้ตรวจสอบความปลอดภัย",
        "ความมั่นคงปลอดภัยสารสนเทศ",
        Role.SECURITY_REVIEWER,
    ),
    _mock_user(
        "10000000-0000-0000-0000-000000000006",
        "admin@autogov.local",
        "ปกรณ์ ผู้ดูแลระบบ",
        "เทคโนโลยีสารสนเทศ",
        Role.ADMIN,
    ),
    _mock_user(
        "10000000-0000-0000-0000-000000000007",
        "auditor@autogov.local",
        "สุภาวดี ผู้ตรวจสอบ",
        "ตรวจสอบภายใน",
        Role.AUDITOR,
    ),
)


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def get_mock_user(user_id: UUID) -> AuthUser | None:
    return next((user for user in MOCK_USERS if user.id == user_id), None)


def get_database_session(database: Session, raw_token: str) -> AuthSession | None:
    now = datetime.now(UTC)
    return database.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(raw_token),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
    )


def get_user_roles(database: Session, user: User) -> list[UserRoleAssignment]:
    assignments = list(
        database.scalars(
            select(UserRoleAssignment)
            .where(
                UserRoleAssignment.user_id == user.id,
                UserRoleAssignment.active.is_(True),
            )
            .order_by(UserRoleAssignment.role, UserRoleAssignment.scope_type)
        )
    )
    if assignments:
        return assignments
    return [
        UserRoleAssignment(
            user_id=user.id,
            role=user.role,
            scope_type=RoleScopeType.GLOBAL,
            scope_value="",
            source="LEGACY",
            active=True,
        )
    ]


def build_database_auth_user(
    database: Session,
    user: User,
    active_role: Role,
) -> AuthUser:
    assignments = get_user_roles(database, user)
    roles = list(dict.fromkeys(assignment.role for assignment in assignments))
    selected_role = active_role if active_role in roles else roles[0]
    return AuthUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        department=user.department,
        role=selected_role,
        roles=roles,
        role_scopes=[
            RoleAssignmentView(
                role=assignment.role,
                scope_type=assignment.scope_type,
                scope_value=assignment.scope_value,
            )
            for assignment in assignments
        ],
        permissions=permissions_for_role(selected_role),
        auth_mode="local" if user.external_id.startswith("local:") else "oidc",
    )
