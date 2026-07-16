from functools import lru_cache
from urllib.parse import urlparse

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "SiDataReq API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_secret_key: SecretStr = SecretStr("development-only-change-me")
    database_url: str = "postgresql+psycopg://autogov:autogov@localhost:5432/autogov"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    api_docs_enabled: bool = True
    database_pool_size: int = 10
    database_max_overflow: int = 20
    database_pool_recycle_seconds: int = 1800
    database_connect_timeout_seconds: int = 5
    database_pool_timeout_seconds: int = 5
    metrics_enabled: bool = True
    metrics_token: SecretStr | None = None

    mock_auth_enabled: bool = True
    mock_auth_cookie_name: str = "autogov_mock_user"
    auth_cookie_name: str = "autogov_session"
    auth_cookie_secure: bool = False
    auth_session_hours: int = 8
    auth_session_touch_interval_seconds: int = 300
    app_frontend_url: str = "http://localhost:8080"

    oidc_issuer_url: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: SecretStr | None = None
    oidc_redirect_uri: str | None = None
    oidc_scopes: str = "openid profile email"
    oidc_verify_ssl: bool = True
    oidc_timeout_seconds: float = 15.0
    oidc_client_auth_method: str = "client_secret_post"
    oidc_allowed_algorithms: str = "RS256"
    oidc_group_claim: str = "groups"
    oidc_department_claim: str = "department"
    oidc_role_mapping_json: str = "{}"
    oidc_default_role: str = "REQUESTER"

    local_auth_enabled: bool = False
    local_auth_allowed_domains: str = ""
    local_auth_password_iterations: int = 600_000
    email_verification_hours: int = 24
    password_reset_minutes: int = 30
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from_email: str | None = None
    smtp_use_ssl: bool = False
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = 15.0

    openmetadata_base_url: str | None = None
    openmetadata_api_token: SecretStr | None = None
    openmetadata_api_version: str | None = None
    openmetadata_verify_ssl: bool = True
    openmetadata_mock_mode: bool = False
    openmetadata_timeout_seconds: float = 15.0
    openmetadata_cache_ttl_seconds: int = 60

    attachment_storage_path: str = ".attachments"
    attachment_max_bytes: int = 5_242_880
    attachment_url_ttl_seconds: int = 300
    malware_scanner_mode: str = "placeholder"
    malware_scanner_url: str | None = None
    malware_scanner_token: SecretStr | None = None
    malware_scanner_timeout_seconds: float = 15.0
    malware_scanner_max_attempts: int = 3
    malware_scanner_retry_backoff_seconds: float = 0.2

    @field_validator("openmetadata_base_url")
    @classmethod
    def validate_openmetadata_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip().rstrip("/")
        parsed = urlparse(normalized)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("OPENMETADATA_BASE_URL must be an absolute HTTP(S) URL")
        return normalized

    @field_validator("oidc_issuer_url", "oidc_redirect_uri", "app_frontend_url")
    @classmethod
    def validate_application_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip().rstrip("/")
        parsed = urlparse(normalized)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Application and OIDC URLs must be absolute HTTP(S) URLs")
        return normalized

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def local_auth_allowed_domain_list(self) -> list[str]:
        return [
            domain.strip().lower()
            for domain in self.local_auth_allowed_domains.split(",")
            if domain.strip()
        ]

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() in {"development", "test"}

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.oidc_issuer_url and self.oidc_client_id and self.oidc_redirect_uri)

    @property
    def secure_auth_cookies(self) -> bool:
        return self.auth_cookie_secure or not self.is_development

    def validate_runtime(self) -> None:
        if self.is_development:
            return
        problems: list[str] = []
        secret = self.app_secret_key.get_secret_value()
        if len(secret) < 32 or any(
            marker in secret.lower() for marker in ("development", "replace")
        ):
            problems.append("APP_SECRET_KEY must be a non-default value of at least 32 characters")
        if self.mock_auth_enabled:
            problems.append("MOCK_AUTH_ENABLED must be false")
        if not self.auth_cookie_secure:
            problems.append("AUTH_COOKIE_SECURE must be true")
        if self.api_docs_enabled:
            problems.append("API_DOCS_ENABLED must be false")
        if self.metrics_enabled and (
            self.metrics_token is None or len(self.metrics_token.get_secret_value()) < 32
        ):
            problems.append("METRICS_TOKEN must contain at least 32 characters")
        if not self.app_frontend_url.startswith("https://"):
            problems.append("APP_FRONTEND_URL must use HTTPS")
        if not 1 <= self.database_connect_timeout_seconds <= 30:
            problems.append("DATABASE_CONNECT_TIMEOUT_SECONDS must be between 1 and 30")
        if not 1 <= self.database_pool_timeout_seconds <= 30:
            problems.append("DATABASE_POOL_TIMEOUT_SECONDS must be between 1 and 30")
        try:
            database = make_url(self.database_url)
            if not database.drivername.startswith("postgresql"):
                problems.append("DATABASE_URL must use PostgreSQL")
            if database.username == "autogov" and database.password == "autogov":
                problems.append("DATABASE_URL must not use default credentials")
        except ArgumentError:
            problems.append("DATABASE_URL must be a valid SQLAlchemy URL")
        if not self.oidc_enabled and not self.local_auth_enabled:
            problems.append("OIDC or local authentication must be enabled")
        if self.oidc_enabled and not self.oidc_verify_ssl:
            problems.append("OIDC SSL verification must be enabled")
        oidc_values = (self.oidc_issuer_url, self.oidc_client_id, self.oidc_redirect_uri)
        if any(oidc_values) and not all(oidc_values):
            problems.append("OIDC issuer, client ID, and redirect URI must be configured together")
        if self.oidc_enabled and (
            self.oidc_client_secret is None or not self.oidc_client_secret.get_secret_value()
        ):
            problems.append("OIDC_CLIENT_SECRET must be supplied for production OIDC")
        algorithms = self.oidc_allowed_algorithms.split(",")
        if any(algorithm.strip().upper().startswith("HS") for algorithm in algorithms):
            problems.append("OIDC_ALLOWED_ALGORITHMS must not permit symmetric HS algorithms")
        if self.local_auth_enabled:
            if self.local_auth_password_iterations < 600_000:
                problems.append("LOCAL_AUTH_PASSWORD_ITERATIONS must be at least 600000")
            if not self.local_auth_allowed_domain_list:
                problems.append("LOCAL_AUTH_ALLOWED_DOMAINS must be explicit")
            if not self.smtp_host or not self.smtp_from_email:
                problems.append("SMTP host and sender must be configured")
            if self.smtp_username and (
                self.smtp_password is None or not self.smtp_password.get_secret_value()
            ):
                problems.append("SMTP_PASSWORD is required when SMTP_USERNAME is configured")
            if not self.smtp_use_ssl and not self.smtp_starttls:
                problems.append("SMTP TLS must be enabled")
        if not self.openmetadata_base_url or not self.openmetadata_base_url.startswith("https://"):
            problems.append("OPENMETADATA_BASE_URL must use HTTPS")
        if self.openmetadata_mock_mode or not self.openmetadata_verify_ssl:
            problems.append("OpenMetadata mock mode must be disabled and SSL verification enabled")
        if (
            self.openmetadata_api_token is None
            or not self.openmetadata_api_token.get_secret_value()
        ):
            problems.append("OPENMETADATA_API_TOKEN must be configured")
        if "*" in self.allowed_host_list or not self.allowed_host_list:
            problems.append("ALLOWED_HOSTS must contain explicit hosts")
        if any(
            origin == "*" or not origin.startswith("https://")
            for origin in self.cors_origin_list
        ):
            problems.append("CORS_ORIGINS must contain explicit HTTPS origins")
        if self.malware_scanner_mode != "http" or not self.malware_scanner_url:
            problems.append("a production HTTP malware scanner must be configured")
        elif not self.malware_scanner_url.startswith("https://"):
            problems.append("MALWARE_SCANNER_URL must use HTTPS")
        if not 1 <= self.malware_scanner_max_attempts <= 5:
            problems.append("MALWARE_SCANNER_MAX_ATTEMPTS must be between 1 and 5")
        if not self.attachment_storage_path.startswith(("/", "\\\\")):
            problems.append("ATTACHMENT_STORAGE_PATH must be absolute")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
