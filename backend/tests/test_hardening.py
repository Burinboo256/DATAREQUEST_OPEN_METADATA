import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.services.attachments import AttachmentValidationError, HttpMalwareScanner

client = TestClient(app)


def production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "production",
        "app_secret_key": "production-secret-value-with-more-than-32-characters",
        "database_url": "postgresql+psycopg://sidatareq:strong-password@db/sidatareq",
        "metrics_token": "metrics-secret-value-with-more-than-32-characters",
        "mock_auth_enabled": False,
        "auth_cookie_secure": True,
        "api_docs_enabled": False,
        "app_frontend_url": "https://autogov.example.org",
        "cors_origins": "https://autogov.example.org",
        "allowed_hosts": "autogov.example.org",
        "oidc_issuer_url": "https://identity.example.org",
        "oidc_client_id": "autogov",
        "oidc_client_secret": "oidc-production-secret",
        "oidc_redirect_uri": "https://autogov.example.org/api/auth/oidc/callback",
        "oidc_verify_ssl": True,
        "openmetadata_base_url": "https://metadata.example.org",
        "openmetadata_api_token": "openmetadata-production-token",
        "openmetadata_mock_mode": False,
        "openmetadata_verify_ssl": True,
        "malware_scanner_mode": "http",
        "malware_scanner_url": "https://scanner.example.org/scan",
        "attachment_storage_path": "/data/attachments",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_configuration_fails_closed_and_accepts_hardened_values() -> None:
    with pytest.raises(ValueError, match="Unsafe production configuration"):
        Settings(app_env="production").validate_runtime()
    production_settings().validate_runtime()


def test_production_accepts_hardened_local_auth_without_oidc() -> None:
    settings = production_settings(
        oidc_issuer_url=None,
        oidc_client_id=None,
        oidc_redirect_uri=None,
        local_auth_enabled=True,
        local_auth_allowed_domains="example.org",
        smtp_host="smtp.gmail.com",
        smtp_from_email="autogov@example.org",
        smtp_starttls=True,
    )
    settings.validate_runtime()

    settings.local_auth_password_iterations = 599_999
    with pytest.raises(ValueError, match="PASSWORD_ITERATIONS"):
        settings.validate_runtime()


def test_api_responses_have_security_headers_and_sanitize_correlation_ids() -> None:
    response = client.get("/api/health", headers={"X-Correlation-ID": "bad header value"})
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert re.fullmatch(r"[0-9a-f-]{36}", response.headers["x-correlation-id"])


def test_production_cookie_mutation_requires_same_origin_evidence() -> None:
    app.dependency_overrides[get_settings] = lambda: production_settings()
    try:
        response = client.post("/api/auth/logout")
        assert response.status_code == 403
        allowed = client.post(
            "/api/auth/logout",
            headers={"Origin": "https://autogov.example.org"},
        )
        assert allowed.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_http_malware_scanner_accepts_only_a_clean_normalized_result() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer scanner-secret"
        assert request.content == b"safe-content"
        return httpx.Response(200, json={"status": "CLEAN"})

    settings = production_settings(malware_scanner_token="scanner-secret")
    scanner = HttpMalwareScanner(settings, httpx.MockTransport(handler))
    assert scanner.scan(b"safe-content") == "CLEAN"

    invalid = HttpMalwareScanner(
        settings,
        httpx.MockTransport(lambda _request: httpx.Response(200, json={"status": "UNKNOWN"})),
    )
    with pytest.raises(AttachmentValidationError, match="invalid response"):
        invalid.scan(b"safe-content")
