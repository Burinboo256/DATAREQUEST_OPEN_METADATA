import base64
import hashlib
import hmac
import html
import re
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Protocol

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.metrics import metrics
from app.models import AuditEvent, AuthSession, LocalAuthToken, User, UserRoleAssignment
from app.models.enums import Role, RoleScopeType
from app.schemas.auth import AuthUser, LocalRegisterRequest
from app.services.auth import build_database_auth_user, hash_token

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VERIFY_EMAIL = "VERIFY_EMAIL"
RESET_PASSWORD = "RESET_PASSWORD"
DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$600000$ZHVtbXktc2FsdA==$"
    "88b0c59425fd181907bde2b2bb10d69e28d4c8ee370d63ce75b29034ad800119"
)


class LocalAuthError(Exception):
    pass


class EmailDeliveryError(Exception):
    pass


class EmailSender(Protocol):
    def send_verification(self, recipient: str, display_name: str, token: str) -> None: ...
    def send_password_reset(self, recipient: str, display_name: str, token: str) -> None: ...


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_verification(self, recipient: str, display_name: str, token: str) -> None:
        url = f"{self.settings.app_frontend_url}/confirm-email?token={token}"
        self._send(
            recipient,
            "ยืนยันอีเมลสำหรับ SiDataReq",
            display_name,
            "ยืนยันอีเมล",
            url,
            "ลิงก์นี้มีอายุจำกัดและใช้ได้ครั้งเดียว",
        )

    def send_password_reset(self, recipient: str, display_name: str, token: str) -> None:
        url = f"{self.settings.app_frontend_url}/reset-password?token={token}"
        self._send(
            recipient,
            "ตั้งรหัสผ่านใหม่สำหรับ SiDataReq",
            display_name,
            "ตั้งรหัสผ่านใหม่",
            url,
            "หากคุณไม่ได้ร้องขอ กรุณาเพิกเฉยต่ออีเมลนี้",
        )

    def _send(
        self,
        recipient: str,
        subject: str,
        display_name: str,
        action: str,
        url: str,
        note: str,
    ) -> None:
        if not self.settings.smtp_host or not self.settings.smtp_from_email:
            raise EmailDeliveryError("Email delivery is not configured")
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.settings.smtp_from_email
        message["To"] = recipient
        message.set_content(f"สวัสดี {display_name}\n\n{action}: {url}\n\n{note}")
        safe_name = html.escape(display_name)
        safe_url = html.escape(url, quote=True)
        message.add_alternative(
            f"<p>สวัสดี {safe_name}</p><p><a href=\"{safe_url}\">{action}</a></p><p>{note}</p>",
            subtype="html",
        )
        try:
            with self._connect() as connection:
                if self.settings.smtp_username:
                    password = self.settings.smtp_password
                    if password is None:
                        raise EmailDeliveryError("SMTP password is not configured")
                    connection.login(self.settings.smtp_username, password.get_secret_value())
                connection.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            metrics.increment_failure("smtp")
            raise EmailDeliveryError("Email delivery failed") from exc

    def health_check(self) -> None:
        """Authenticate and issue SMTP NOOP without delivering a message."""
        try:
            with self._connect() as connection:
                if self.settings.smtp_username:
                    password = self.settings.smtp_password
                    if password is None:
                        raise EmailDeliveryError("SMTP password is not configured")
                    connection.login(self.settings.smtp_username, password.get_secret_value())
                code, _message = connection.noop()
                if code >= 400:
                    raise EmailDeliveryError("SMTP health check failed")
        except (OSError, smtplib.SMTPException) as exc:
            metrics.increment_failure("smtp")
            raise EmailDeliveryError("SMTP health check failed") from exc

    def _connect(self) -> smtplib.SMTP:
        host = self.settings.smtp_host
        if host is None:
            raise EmailDeliveryError("SMTP host is not configured")
        context = ssl.create_default_context()
        if self.settings.smtp_use_ssl:
            return smtplib.SMTP_SSL(
                host,
                self.settings.smtp_port,
                timeout=self.settings.smtp_timeout_seconds,
                context=context,
            )
        connection = smtplib.SMTP(
            host,
            self.settings.smtp_port,
            timeout=self.settings.smtp_timeout_seconds,
        )
        if self.settings.smtp_starttls:
            connection.starttls(context=context)
        return connection


def password_hash(password: str, iterations: int) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(salt)}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, raw_iterations, raw_salt, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(raw_salt, validate=True)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt, int(raw_iterations)
        ).hex()
        return hmac.compare_digest(digest, expected)
    except (ValueError, TypeError):
        return False


def register_local_user(
    database: Session,
    payload: LocalRegisterRequest,
    settings: Settings,
    sender: EmailSender,
    correlation_id: str,
) -> None:
    _ensure_enabled(settings)
    email = _validated_email(payload.email, settings)
    existing = database.scalar(select(User).where(User.email == email))
    if existing is not None and (
        existing.email_verified_at is not None or existing.password_hash is None
    ):
        return
    if existing is None:
        user = User(
            external_id=f"local:{hashlib.sha256(email.encode()).hexdigest()}",
            email=email,
            display_name=payload.display_name.strip(),
            department=payload.department.strip(),
            role=Role.REQUESTER,
            active=False,
            password_hash=password_hash(payload.password, settings.local_auth_password_iterations),
        )
        database.add(user)
        database.flush()
        database.add(
            UserRoleAssignment(
                user_id=user.id,
                role=Role.REQUESTER,
                scope_type=RoleScopeType.GLOBAL,
                scope_value="",
                source="LOCAL",
                active=True,
            )
        )
    else:
        user = existing
        user.display_name = payload.display_name.strip()
        user.department = payload.department.strip()
        user.password_hash = password_hash(
            payload.password, settings.local_auth_password_iterations
        )
    token = _issue_token(
        database,
        user,
        VERIFY_EMAIL,
        timedelta(hours=settings.email_verification_hours),
    )
    _audit(database, user, "LOCAL_ACCOUNT_REGISTERED", correlation_id)
    database.commit()
    try:
        sender.send_verification(email, user.display_name, token)
    except EmailDeliveryError:
        return


def confirm_email(
    database: Session,
    raw_token: str,
    settings: Settings,
    correlation_id: str,
) -> None:
    _ensure_enabled(settings)
    token = _valid_token(database, raw_token, VERIFY_EMAIL)
    token.user.email_verified_at = datetime.now(UTC)
    token.user.active = True
    token.consumed_at = datetime.now(UTC)
    _audit(database, token.user, "LOCAL_EMAIL_VERIFIED", correlation_id)
    database.commit()


def login_local_user(
    database: Session,
    email: str,
    password: str,
    settings: Settings,
    correlation_id: str,
    source_ip: str | None,
    user_agent: str | None,
) -> tuple[str, AuthUser]:
    _ensure_enabled(settings)
    normalized = email.strip().lower()
    user = database.scalar(select(User).where(User.email == normalized))
    encoded = user.password_hash if user is not None and user.password_hash else DUMMY_PASSWORD_HASH
    valid = verify_password(password, encoded)
    if not valid or user is None or not user.active or user.email_verified_at is None:
        raise LocalAuthError("Email or password is invalid")
    raw_session = secrets.token_urlsafe(48)
    now = datetime.now(UTC)
    database.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(raw_session),
            active_role=user.role,
            expires_at=now + timedelta(hours=settings.auth_session_hours),
            last_seen_at=now,
            source_ip=source_ip,
            user_agent=user_agent,
        )
    )
    _audit(database, user, "LOCAL_LOGIN", correlation_id)
    database.commit()
    return raw_session, build_database_auth_user(database, user, user.role)


def request_password_reset(
    database: Session,
    email: str,
    settings: Settings,
    sender: EmailSender,
    correlation_id: str,
) -> None:
    _ensure_enabled(settings)
    user = database.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or user.password_hash is None or user.email_verified_at is None:
        return
    token = _issue_token(
        database, user, RESET_PASSWORD, timedelta(minutes=settings.password_reset_minutes)
    )
    _audit(database, user, "PASSWORD_RESET_REQUESTED", correlation_id)
    database.commit()
    try:
        sender.send_password_reset(user.email, user.display_name, token)
    except EmailDeliveryError:
        return


def reset_password(
    database: Session,
    raw_token: str,
    password: str,
    settings: Settings,
    correlation_id: str,
) -> None:
    _ensure_enabled(settings)
    token = _valid_token(database, raw_token, RESET_PASSWORD)
    token.user.password_hash = password_hash(password, settings.local_auth_password_iterations)
    token.consumed_at = datetime.now(UTC)
    database.execute(
        update(AuthSession)
        .where(AuthSession.user_id == token.user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    _audit(database, token.user, "PASSWORD_RESET_COMPLETED", correlation_id)
    database.commit()


def _issue_token(database: Session, user: User, purpose: str, lifetime: timedelta) -> str:
    now = datetime.now(UTC)
    database.execute(
        update(LocalAuthToken)
        .where(
            LocalAuthToken.user_id == user.id,
            LocalAuthToken.purpose == purpose,
            LocalAuthToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    raw = secrets.token_urlsafe(48)
    database.add(
        LocalAuthToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            purpose=purpose,
            expires_at=now + lifetime,
        )
    )
    return raw


def _valid_token(database: Session, raw: str, purpose: str) -> LocalAuthToken:
    token = database.scalar(
        select(LocalAuthToken).where(
            LocalAuthToken.token_hash == hash_token(raw),
            LocalAuthToken.purpose == purpose,
            LocalAuthToken.consumed_at.is_(None),
            LocalAuthToken.expires_at > datetime.now(UTC),
        )
    )
    if token is None:
        raise LocalAuthError("Token is invalid or expired")
    return token


def _validated_email(email: str, settings: Settings) -> str:
    normalized = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(normalized):
        raise LocalAuthError("Email is invalid")
    allowed = settings.local_auth_allowed_domain_list
    domain = normalized.rsplit("@", 1)[1]
    if allowed and domain not in allowed:
        raise LocalAuthError("Email domain is not allowed")
    return normalized


def _ensure_enabled(settings: Settings) -> None:
    if not settings.local_auth_enabled:
        raise LocalAuthError("Local authentication is not enabled")


def _audit(database: Session, user: User, action: str, correlation_id: str) -> None:
    database.add(
        AuditEvent(
            actor_id=user.id,
            action=action,
            entity_type="User",
            entity_id=str(user.id),
            previous_value_json={},
            new_value_json={"auth_mode": "local"},
            correlation_id=correlation_id,
        )
    )


def _b64(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")
