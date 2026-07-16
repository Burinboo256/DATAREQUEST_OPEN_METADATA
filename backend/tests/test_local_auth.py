from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.base import Base
from app.models import AuthSession, LocalAuthToken, User
from app.schemas.auth import LocalRegisterRequest
from app.services.local_auth import (
    LocalAuthError,
    confirm_email,
    login_local_user,
    register_local_user,
    request_password_reset,
    reset_password,
)


class RecordingSender:
    verification_token: str | None = None
    reset_token: str | None = None

    def send_verification(self, recipient: str, display_name: str, token: str) -> None:
        assert recipient == "requester@example.org"
        self.verification_token = token

    def send_password_reset(self, recipient: str, display_name: str, token: str) -> None:
        assert recipient == "requester@example.org"
        self.reset_token = token


def test_local_registration_verification_login_and_password_reset() -> None:
    settings = Settings(
        local_auth_enabled=True,
        local_auth_allowed_domains="example.org",
        local_auth_password_iterations=2_000,
    )
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    sender = RecordingSender()

    with Session(engine) as database:
        register_local_user(
            database,
            LocalRegisterRequest(
                email="Requester@Example.org",
                password="First-Strong-Password1",
                display_name="Local Requester",
                department="Data Office",
            ),
            settings,
            sender,
            "register-correlation",
        )
        user = database.scalar(select(User).where(User.email == "requester@example.org"))
        assert user is not None
        assert user.active is False
        assert user.password_hash is not None
        assert "First-Strong-Password1" not in user.password_hash
        assert sender.verification_token is not None
        assert database.scalar(select(LocalAuthToken)).token_hash != sender.verification_token  # type: ignore[union-attr]

        try:
            login_local_user(
                database,
                user.email,
                "First-Strong-Password1",
                settings,
                "login-before-confirm",
                None,
                None,
            )
        except LocalAuthError:
            pass
        else:
            raise AssertionError("Unverified account must not log in")

        confirm_email(database, sender.verification_token, settings, "confirm-correlation")
        session_token, auth_user = login_local_user(
            database,
            user.email,
            "First-Strong-Password1",
            settings,
            "login-correlation",
            "127.0.0.1",
            "test-agent",
        )
        assert auth_user.auth_mode == "local"
        assert session_token

        request_password_reset(
            database,
            user.email,
            settings,
            sender,
            "forgot-correlation",
        )
        assert sender.reset_token is not None
        reset_password(
            database,
            sender.reset_token,
            "Second-Strong-Password2",
            settings,
            "reset-correlation",
        )
        assert all(
            session.revoked_at is not None
            for session in database.scalars(select(AuthSession))
        )
        _, reset_user = login_local_user(
            database,
            user.email,
            "Second-Strong-Password2",
            settings,
            "second-login",
            None,
            None,
        )
        assert reset_user.id == user.id


def test_local_registration_rejects_unapproved_email_domain() -> None:
    settings = Settings(
        local_auth_enabled=True,
        local_auth_allowed_domains="example.org",
        local_auth_password_iterations=1_000,
    )
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        try:
            register_local_user(
                database,
                LocalRegisterRequest(
                    email="user@gmail.com",
                    password="Strong-Password-123",
                    display_name="Outside User",
                    department="External",
                ),
                settings,
                RecordingSender(),
                "domain-correlation",
            )
        except LocalAuthError as exc:
            assert "domain" in str(exc).lower()
        else:
            raise AssertionError("Unapproved domain must be rejected")
