import base64
import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AuditEvent, AuthSession, OidcLoginState, User, UserRoleAssignment
from app.models.enums import Role, RoleScopeType
from app.schemas.auth import AuthUser
from app.services.auth import build_database_auth_user, hash_token


class OidcError(Exception):
    pass


@dataclass(frozen=True)
class OidcLoginStart:
    authorization_url: str
    state: str


@dataclass(frozen=True)
class OidcLoginResult:
    session_token: str
    user: AuthUser


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _claim_value(claims: dict[str, Any], path: str) -> object:
    value: object = claims
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def _role_mapping(settings: Settings) -> dict[str, Role]:
    try:
        raw_mapping = json.loads(settings.oidc_role_mapping_json)
        if not isinstance(raw_mapping, dict):
            raise ValueError
        return {str(group): Role(str(role)) for group, role in raw_mapping.items()}
    except (json.JSONDecodeError, ValueError) as exc:
        raise OidcError("OIDC role mapping configuration is invalid") from exc


async def _get_discovery(settings: Settings, client: httpx.AsyncClient) -> dict[str, Any]:
    if not settings.oidc_enabled or settings.oidc_issuer_url is None:
        raise OidcError("OIDC is not configured")
    if not settings.is_development and not settings.oidc_issuer_url.startswith("https://"):
        raise OidcError("OIDC issuer must use HTTPS outside development")
    response = await client.get(
        f"{settings.oidc_issuer_url}/.well-known/openid-configuration",
        headers={"Accept": "application/json"},
    )
    response.raise_for_status()
    payload: dict[str, Any] = response.json()
    issuer = str(payload.get("issuer", "")).rstrip("/")
    if issuer != settings.oidc_issuer_url:
        raise OidcError("OIDC issuer mismatch")
    for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        endpoint = str(payload.get(field, ""))
        if not endpoint.startswith(("https://", "http://")):
            raise OidcError("OIDC discovery is missing required endpoints")
        if not settings.is_development and not endpoint.startswith("https://"):
            raise OidcError("OIDC endpoints must use HTTPS outside development")
    return payload


async def start_login(
    settings: Settings,
    database: Session,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OidcLoginStart:
    if settings.oidc_client_id is None or settings.oidc_redirect_uri is None:
        raise OidcError("OIDC is not configured")
    if not settings.is_development and (
        not settings.oidc_redirect_uri.startswith("https://")
        or not settings.app_frontend_url.startswith("https://")
    ):
        raise OidcError("OIDC callback and frontend URLs must use HTTPS outside development")
    async with httpx.AsyncClient(
        timeout=settings.oidc_timeout_seconds,
        verify=settings.oidc_verify_ssl,
        transport=transport,
    ) as client:
        discovery = await _get_discovery(settings, client)

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    database.add(
        OidcLoginState(
            state_hash=hash_token(state),
            nonce=nonce,
            code_verifier=verifier,
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    database.commit()
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.oidc_client_id,
            "redirect_uri": settings.oidc_redirect_uri,
            "scope": settings.oidc_scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": _pkce_challenge(verifier),
            "code_challenge_method": "S256",
        }
    )
    return OidcLoginStart(
        authorization_url=f"{discovery['authorization_endpoint']}?{query}", state=state
    )


def _validate_id_token(
    settings: Settings,
    discovery: dict[str, Any],
    jwks: dict[str, Any],
    id_token: str,
    expected_nonce: str,
) -> dict[str, Any]:
    header = jwt.get_unverified_header(id_token)
    algorithm = str(header.get("alg", ""))
    allowed = {item.strip() for item in settings.oidc_allowed_algorithms.split(",") if item.strip()}
    if algorithm not in allowed:
        raise OidcError("OIDC token uses an unsupported signing algorithm")
    key_id = header.get("kid")
    keys = jwks.get("keys")
    if not isinstance(keys, list):
        raise OidcError("OIDC JWKS response is invalid")
    key_data = next(
        (item for item in keys if isinstance(item, dict) and item.get("kid") == key_id), None
    )
    if key_data is None:
        raise OidcError("OIDC signing key was not found")
    signing_key = jwt.PyJWK.from_dict(key_data).key
    claims: dict[str, Any] = jwt.decode(
        id_token,
        signing_key,
        algorithms=[algorithm],
        audience=settings.oidc_client_id,
        issuer=str(discovery["issuer"]),
        options={"require": ["exp", "iat", "sub", "iss", "aud"]},
    )
    if not secrets.compare_digest(str(claims.get("nonce", "")), expected_nonce):
        raise OidcError("OIDC nonce validation failed")
    return claims


def _mapped_roles(settings: Settings, claims: dict[str, Any]) -> list[Role]:
    raw_groups = _claim_value(claims, settings.oidc_group_claim)
    groups = [str(item) for item in raw_groups] if isinstance(raw_groups, list) else []
    mapping = _role_mapping(settings)
    roles = [role for role in Role if any(mapping.get(group) == role for group in groups)]
    if not roles:
        try:
            roles = [Role(settings.oidc_default_role)]
        except ValueError as exc:
            raise OidcError("OIDC default role is invalid") from exc
    return roles


def _upsert_user(
    settings: Settings,
    database: Session,
    claims: dict[str, Any],
) -> tuple[User, list[Role]]:
    subject = str(claims.get("sub", "")).strip()
    email = str(claims.get("email", "")).strip().lower()
    if not subject or not email:
        raise OidcError("OIDC token must include subject and email claims")
    issuer_key = hashlib.sha256(str(settings.oidc_issuer_url).encode("utf-8")).hexdigest()[:16]
    external_id = f"oidc:{issuer_key}:{subject}"[:255]
    user = database.scalar(select(User).where(User.external_id == external_id))
    if user is None:
        user = database.scalar(select(User).where(User.email == email))
        if user is not None and not user.external_id.startswith("mock:"):
            raise OidcError("OIDC email is already linked to another identity")
    roles = _mapped_roles(settings, claims)
    department_value = _claim_value(claims, settings.oidc_department_claim)
    department = str(department_value or "ไม่ระบุหน่วยงาน")[:255]
    display_name = str(claims.get("name") or claims.get("preferred_username") or email)[:255]
    if user is None:
        user = User(
            external_id=external_id,
            email=email,
            display_name=display_name,
            department=department,
            role=roles[0],
            active=True,
        )
        database.add(user)
        database.flush()
    else:
        user.external_id = external_id
        user.display_name = display_name
        user.department = department
        user.role = roles[0]

    admin_assignments = list(
        database.scalars(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user.id,
                UserRoleAssignment.source == "ADMIN",
                UserRoleAssignment.active.is_(True),
            )
        )
    )
    if admin_assignments:
        roles = sorted(
            {assignment.role for assignment in admin_assignments},
            key=list(Role).index,
        )
        user.role = roles[0]
        database.flush()
        return user, roles

    oidc_assignments = list(
        database.scalars(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user.id,
                UserRoleAssignment.source == "OIDC",
            )
        )
    )
    for assignment in oidc_assignments:
        assignment.active = assignment.role in roles
    for role in roles:
        existing_assignment = database.scalar(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user.id,
                UserRoleAssignment.role == role,
                UserRoleAssignment.scope_type == RoleScopeType.GLOBAL,
                UserRoleAssignment.scope_value == "",
            )
        )
        if existing_assignment is None:
            database.add(
                UserRoleAssignment(
                    user_id=user.id,
                    role=role,
                    scope_type=RoleScopeType.GLOBAL,
                    scope_value="",
                    source="OIDC",
                    active=True,
                )
            )
        else:
            existing_assignment.active = True
    database.flush()
    return user, roles


async def complete_login(
    settings: Settings,
    database: Session,
    code: str,
    state: str,
    cookie_state: str,
    source_ip: str | None,
    user_agent: str | None,
    correlation_id: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OidcLoginResult:
    if not secrets.compare_digest(state, cookie_state):
        raise OidcError("OIDC state validation failed")
    now = datetime.now(UTC)
    login_state = database.scalar(
        select(OidcLoginState).where(
            OidcLoginState.state_hash == hash_token(state),
            OidcLoginState.consumed_at.is_(None),
            OidcLoginState.expires_at > now,
        )
    )
    if login_state is None:
        raise OidcError("OIDC login state is invalid or expired")
    if settings.oidc_client_id is None or settings.oidc_redirect_uri is None:
        raise OidcError("OIDC is not configured")

    async with httpx.AsyncClient(
        timeout=settings.oidc_timeout_seconds,
        verify=settings.oidc_verify_ssl,
        transport=transport,
    ) as client:
        discovery = await _get_discovery(settings, client)
        token_data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.oidc_redirect_uri,
            "client_id": settings.oidc_client_id,
            "code_verifier": login_state.code_verifier,
        }
        secret = settings.oidc_client_secret
        client_auth: httpx.BasicAuth | None = None
        if secret is not None and secret.get_secret_value():
            if settings.oidc_client_auth_method == "client_secret_basic":
                client_auth = httpx.BasicAuth(settings.oidc_client_id, secret.get_secret_value())
            else:
                token_data["client_secret"] = secret.get_secret_value()
        if client_auth is None:
            token_response = await client.post(
                str(discovery["token_endpoint"]),
                data=token_data,
                headers={"Accept": "application/json"},
            )
        else:
            token_response = await client.post(
                str(discovery["token_endpoint"]),
                data=token_data,
                auth=client_auth,
                headers={"Accept": "application/json"},
            )
        token_response.raise_for_status()
        token_payload: dict[str, Any] = token_response.json()
        id_token = token_payload.get("id_token")
        if not isinstance(id_token, str):
            raise OidcError("OIDC token response did not include an ID token")
        jwks_response = await client.get(str(discovery["jwks_uri"]))
        jwks_response.raise_for_status()
        jwks: dict[str, Any] = jwks_response.json()

    claims = _validate_id_token(settings, discovery, jwks, id_token, login_state.nonce)
    user, roles = _upsert_user(settings, database, claims)
    if not user.active:
        raise OidcError("User account is inactive")
    login_state.consumed_at = now
    raw_session_token = secrets.token_urlsafe(48)
    database.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(raw_session_token),
            active_role=roles[0],
            expires_at=now + timedelta(hours=settings.auth_session_hours),
            last_seen_at=now,
            source_ip=source_ip,
            user_agent=user_agent,
        )
    )
    database.add(
        AuditEvent(
            actor_id=user.id,
            action="LOGIN",
            entity_type="User",
            entity_id=str(user.id),
            previous_value_json={},
            new_value_json={"auth_mode": "oidc"},
            source_ip=source_ip,
            user_agent=user_agent,
            correlation_id=correlation_id,
        )
    )
    database.commit()
    return OidcLoginResult(
        session_token=raw_session_token,
        user=build_database_auth_user(database, user, roles[0]),
    )
