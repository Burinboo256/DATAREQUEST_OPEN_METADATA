import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import app
from app.services.openmetadata import OpenMetadataHealthService

client = TestClient(app)


def test_application_health() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"] == "SiDataReq API"


def test_openmetadata_mock_health() -> None:
    response = client.get("/api/health/openmetadata")

    assert response.status_code == 200
    assert response.json()["status"] == "mock"
    assert response.json()["mode"] == "mock"


async def test_external_openmetadata_health_uses_backend_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer backend-secret"
        if request.url.path.endswith("/system/version"):
            return httpx.Response(200, json={"version": "1.10.0", "revision": "abc123"})
        return httpx.Response(200, json={"data": [], "paging": {"total": 0}})

    settings = Settings(
        _env_file=None,
        app_env="test",
        openmetadata_base_url="https://metadata.example.org",
        openmetadata_api_token=SecretStr("backend-secret"),
        openmetadata_mock_mode=False,
    )
    result = await OpenMetadataHealthService(
        settings, transport=httpx.MockTransport(handler)
    ).check()

    assert result.status == "ok"
    assert result.authentication == "verified"
    assert result.version == "1.10.0"
    assert result.capabilities["tables_read"] is True
    assert "backend-secret" not in result.model_dump_json()


async def test_unconfigured_openmetadata_is_not_reported_connected() -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        openmetadata_base_url=None,
        openmetadata_mock_mode=False,
    )

    result = await OpenMetadataHealthService(settings).check()

    assert result.status == "not_configured"
    assert result.available is False
