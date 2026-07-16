from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.enums import Role


class AdminAuthenticationConfig(BaseModel):
    mock_enabled: bool
    local_enabled: bool
    oidc_enabled: bool
    allowed_email_domains: list[str]
    session_hours: int
    verification_hours: int
    password_reset_minutes: int
    secure_cookie: bool


class AdminEmailConfig(BaseModel):
    configured: bool
    host: str | None
    port: int
    transport: Literal["ssl", "starttls", "plaintext"]
    username_configured: bool
    password_configured: bool
    sender_domain: str | None


class AdminIntegrationConfig(BaseModel):
    openmetadata_configured: bool
    openmetadata_mode: Literal["external", "mock"]
    openmetadata_ssl_verified: bool
    openmetadata_token_configured: bool
    malware_scanner_mode: str
    malware_scanner_configured: bool


class AdminApplicationConfig(BaseModel):
    environment: str
    api_docs_enabled: bool
    allowed_hosts: list[str]
    cors_origins: list[str]
    attachment_max_bytes: int
    attachment_url_ttl_seconds: int


class AdminConfigResponse(BaseModel):
    authentication: AdminAuthenticationConfig
    email: AdminEmailConfig
    integrations: AdminIntegrationConfig
    application: AdminApplicationConfig


class AdminRoleAssignment(BaseModel):
    role: Role
    source: str


class AdminUserView(BaseModel):
    id: UUID
    email: str
    display_name: str
    department: str
    active: bool
    email_verified: bool
    auth_mode: Literal["mock", "oidc", "local"]
    roles: list[AdminRoleAssignment]
    created_at: datetime
    updated_at: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserView]
    total: int
    page: int
    page_size: int


class AdminRoleUpdateRequest(BaseModel):
    roles: list[Role] = Field(min_length=1, max_length=len(Role))

    @field_validator("roles")
    @classmethod
    def roles_must_be_unique(cls, value: list[Role]) -> list[Role]:
        if len(set(value)) != len(value):
            raise ValueError("Roles must be unique")
        return value
