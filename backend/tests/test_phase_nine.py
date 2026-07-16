from collections.abc import Generator
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.phase9_certify import CertificationError, certify
from app.services.attachments import AttachmentValidationError, HttpMalwareScanner
from app.services.local_auth import SmtpEmailSender
from app.services.operational import oidc_probe

client = TestClient(app)


def hardened_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "production",
        "app_secret_key": "production-secret-value-with-more-than-32-characters",
        "database_url": "postgresql+psycopg://sidatareq:strong-password@db/sidatareq",
        "metrics_token": "metrics-secret-value-with-more-than-32-characters",
        "mock_auth_enabled": False,
        "auth_cookie_secure": True,
        "api_docs_enabled": False,
        "app_frontend_url": "https://sidatareq.example.org",
        "cors_origins": "https://sidatareq.example.org",
        "allowed_hosts": "sidatareq.example.org",
        "oidc_issuer_url": "https://identity.example.org",
        "oidc_client_id": "sidatareq",
        "oidc_client_secret": "oidc-production-secret",
        "oidc_redirect_uri": "https://sidatareq.example.org/api/auth/oidc/callback",
        "openmetadata_base_url": "https://metadata.example.org",
        "openmetadata_api_token": "metadata-production-token",
        "openmetadata_mock_mode": False,
        "malware_scanner_mode": "http",
        "malware_scanner_url": "https://scanner.example.org/scan",
        "malware_scanner_retry_backoff_seconds": 0,
        "attachment_storage_path": "/data/attachments",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"metrics_token": None}, "METRICS_TOKEN"),
        ({"oidc_client_secret": None}, "OIDC_CLIENT_SECRET"),
        ({"openmetadata_api_token": None}, "OPENMETADATA_API_TOKEN"),
        ({"oidc_allowed_algorithms": "RS256,HS256"}, "HS algorithms"),
        ({"malware_scanner_max_attempts": 0}, "MAX_ATTEMPTS"),
        ({"database_connect_timeout_seconds": 0}, "CONNECT_TIMEOUT"),
        ({"database_pool_timeout_seconds": 31}, "POOL_TIMEOUT"),
    ],
)
def test_phase_nine_production_requirements_fail_closed(
    override: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        hardened_settings(**override).validate_runtime()


def test_scanner_retries_transient_failures_then_accepts_clean_content() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"status": "CLEAN"})

    scanner = HttpMalwareScanner(hardened_settings(), httpx.MockTransport(handler))
    assert scanner.scan(b"clean") == "CLEAN"
    assert attempts == 3


def test_scanner_does_not_retry_infected_result_and_bounds_timeouts() -> None:
    infected_attempts = 0

    def infected(_request: httpx.Request) -> httpx.Response:
        nonlocal infected_attempts
        infected_attempts += 1
        return httpx.Response(200, json={"status": "INFECTED"})

    scanner = HttpMalwareScanner(hardened_settings(), httpx.MockTransport(infected))
    assert scanner.scan(b"infected") == "INFECTED"
    assert infected_attempts == 1

    timeout_attempts = 0

    def timeout(request: httpx.Request) -> httpx.Response:
        nonlocal timeout_attempts
        timeout_attempts += 1
        raise httpx.ReadTimeout("timed out", request=request)

    scanner = HttpMalwareScanner(hardened_settings(), httpx.MockTransport(timeout))
    with pytest.raises(AttachmentValidationError, match="unavailable"):
        scanner.scan(b"content")
    assert timeout_attempts == 3


async def test_oidc_probe_validates_discovery_issuer_and_https_endpoints() -> None:
    issuer = "https://identity.example.org"

    def discovery(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/authorize",
                "token_endpoint": f"{issuer}/token",
                "jwks_uri": f"{issuer}/keys",
            },
        )

    result = await oidc_probe(hardened_settings(), httpx.MockTransport(discovery))
    assert result.status == "ok"

    invalid = await oidc_probe(
        hardened_settings(),
        httpx.MockTransport(
            lambda _request: httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": "http://identity.example.org/authorize",
                    "token_endpoint": f"{issuer}/token",
                    "jwks_uri": f"{issuer}/keys",
                },
            )
        ),
    )
    assert invalid.status == "unavailable"


def test_smtp_health_check_authenticates_and_does_not_send(monkeypatch: pytest.MonkeyPatch) -> None:
    actions: list[str] = []

    class FakeSmtp:
        def __enter__(self) -> "FakeSmtp":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def login(self, username: str, password: str) -> None:
            actions.append(f"login:{username}:{password}")

        def noop(self) -> tuple[int, bytes]:
            actions.append("noop")
            return (250, b"ok")

    @contextmanager
    def connection() -> Generator[FakeSmtp, None, None]:
        yield FakeSmtp()

    settings = hardened_settings(
        local_auth_enabled=True,
        local_auth_allowed_domains="example.org",
        smtp_host="smtp.example.org",
        smtp_username="service",
        smtp_password="smtp-secret",
        smtp_from_email="noreply@example.org",
    )
    sender = SmtpEmailSender(settings)
    monkeypatch.setattr(sender, "_connect", connection)
    sender.health_check()
    assert actions == ["login:service:smtp-secret", "noop"]


def test_metrics_require_bearer_token_and_use_route_templates() -> None:
    settings = hardened_settings()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        denied = client.get("/api/health/metrics")
        assert denied.status_code == 401
        response = client.get(
            "/api/health/metrics",
            headers={"Authorization": "Bearer metrics-secret-value-with-more-than-32-characters"},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert "sidatareq_http_requests_total" in response.text
    assert "metrics-secret-value" not in response.text


def test_phase_nine_certification_is_sanitized_and_requires_https() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/health":
            return httpx.Response(
                200,
                headers={
                    "X-Content-Type-Options": "nosniff",
                    "X-Frame-Options": "DENY",
                    "Cache-Control": "no-store",
                },
                json={"environment": "production"},
            )
        if request.url.path == "/api/health/database":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/health/openmetadata":
            return httpx.Response(
                200,
                json={"status": "ok", "mode": "external", "ssl": "verified"},
            )
        if request.url.path == "/api/health/integrations":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/auth/config":
            return httpx.Response(
                200,
                json={"mock_enabled": False, "oidc_enabled": True, "local_enabled": False},
            )
        if request.url.path == "/api/health/metrics":
            assert request.headers["authorization"] == "Bearer protected-metrics-token"
            return httpx.Response(200, text="sidatareq_http_requests_total 1\n")
        return httpx.Response(404)

    checks = certify(
        "https://sidatareq.example.org",
        "protected-metrics-token",
        transport=httpx.MockTransport(handler),
    )
    assert all(check.passed for check in checks)
    assert "protected-metrics-token" not in str(checks)

    with pytest.raises(CertificationError, match="HTTPS"):
        certify("http://sidatareq.example.org", "protected-metrics-token")
