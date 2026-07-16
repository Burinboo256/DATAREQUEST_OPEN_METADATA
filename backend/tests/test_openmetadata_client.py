import httpx
import pytest

from app.core.config import Settings
from app.integrations.openmetadata import (
    OpenMetadataAuthenticationError,
    OpenMetadataClient,
)


async def test_client_retries_and_separates_permission_cache_scopes() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"data": [], "paging": {}})

    client = OpenMetadataClient(
        Settings(openmetadata_base_url="https://cache.metadata.example.org"),
        httpx.MockTransport(handler),
    )
    await client.get_json("/v1/domains", cache_scope="user-a")
    await client.get_json("/v1/domains", cache_scope="user-a")
    await client.get_json("/v1/domains", cache_scope="user-b")

    assert calls == 3


async def test_client_maps_unauthorized_without_exposing_upstream_body() -> None:
    client = OpenMetadataClient(
        Settings(openmetadata_base_url="https://auth.metadata.example.org"),
        httpx.MockTransport(
            lambda _request: httpx.Response(401, json={"detail": "upstream secret"})
        ),
    )
    with pytest.raises(OpenMetadataAuthenticationError, match="authentication failed"):
        await client.get_json("/v1/domains", cache_scope="test")
