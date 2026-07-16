from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.enums import Role, RoleScopeType


class RoleAssignmentView(BaseModel):
    role: Role
    scope_type: RoleScopeType
    scope_value: str


class AuthUser(BaseModel):
    id: UUID
    email: str
    display_name: str
    department: str
    role: Role
    roles: list[Role] = Field(default_factory=list)
    role_scopes: list[RoleAssignmentView] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    auth_mode: Literal["mock", "oidc", "local"] = "mock"


class MockLoginRequest(BaseModel):
    user_id: UUID


class ActiveRoleRequest(BaseModel):
    role: Role


class AuthConfig(BaseModel):
    mock_enabled: bool
    oidc_enabled: bool
    local_enabled: bool = False
    login_path: str = "/api/auth/oidc/login"


class LocalRegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=2, max_length=255)
    department: str = Field(min_length=2, max_length=255)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class LocalLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class TokenRequest(BaseModel):
    token: str = Field(min_length=32, max_length=512)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)


class ResetPasswordRequest(TokenRequest):
    password: str = Field(min_length=12, max_length=128)


class AuthMessage(BaseModel):
    message: str


class LogoutResponse(BaseModel):
    logged_out: bool = True
