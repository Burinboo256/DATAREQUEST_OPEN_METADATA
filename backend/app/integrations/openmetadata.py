import asyncio
import logging
import time
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)
_READ_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


class OpenMetadataError(Exception):
    pass


class OpenMetadataAuthenticationError(OpenMetadataError):
    pass


class OpenMetadataPermissionError(OpenMetadataError):
    pass


class OpenMetadataNotFoundError(OpenMetadataError):
    pass


class OpenMetadataCapabilityError(OpenMetadataError):
    pass


class OpenMetadataUnavailableError(OpenMetadataError):
    pass


class OpenMetadataClient:
    """Version-aware, read-only HTTP boundary for the external OpenMetadata server."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport

    async def get_json(
        self,
        path: str,
        params: dict[str, str | int | bool] | None = None,
        *,
        cache_scope: str = "catalog",
        cache: bool = True,
    ) -> dict[str, Any]:
        normalized_params = params or {}
        cache_key = (
            f"{self.settings.openmetadata_base_url}:{cache_scope}:"
            f"{path}:{sorted(normalized_params.items())}"
        )
        now = time.monotonic()
        cached = _READ_CACHE.get(cache_key)
        if cache and cached and cached[0] > now:
            return cached[1]

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.openmetadata_timeout_seconds,
                verify=self.settings.openmetadata_verify_ssl,
                transport=self.transport,
            ) as client:
                response: httpx.Response | None = None
                for attempt in range(2):
                    response = await client.get(
                        self._url(path), headers=self._headers(), params=normalized_params
                    )
                    if response.status_code != 429 and response.status_code < 500:
                        break
                    if attempt == 0:
                        await asyncio.sleep(0.1)
                assert response is not None
                self._raise_for_status(response)
                payload = response.json()
                if not isinstance(payload, dict):
                    raise OpenMetadataCapabilityError(
                        "OpenMetadata returned an unsupported response"
                    )
                if cache:
                    self._store_cache(cache_key, payload, now)
                return payload
        except OpenMetadataError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise OpenMetadataUnavailableError(
                "OpenMetadata is temporarily unavailable"
            ) from exc
        finally:
            logger.info(
                "OpenMetadata read path=%s duration_ms=%d",
                path,
                round((time.perf_counter() - started) * 1000),
            )

    async def version(self) -> str:
        payload = await self.get_json("/v1/system/version", cache_scope="system")
        version = payload.get("version")
        if not version:
            raise OpenMetadataCapabilityError("OpenMetadata version field is unavailable")
        return str(version)

    def _url(self, path: str) -> str:
        if self.settings.openmetadata_base_url is None:
            raise OpenMetadataUnavailableError("OpenMetadata is not configured")
        base = self.settings.openmetadata_base_url
        api_base = base if base.endswith("/api") else f"{base}/api"
        return f"{api_base}{path}"

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        token = self.settings.openmetadata_api_token
        if token is not None and token.get_secret_value():
            headers["Authorization"] = f"Bearer {token.get_secret_value()}"
        return headers

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code == 401:
            raise OpenMetadataAuthenticationError("OpenMetadata authentication failed")
        if response.status_code == 403:
            raise OpenMetadataPermissionError("OpenMetadata permission denied")
        if response.status_code == 404:
            raise OpenMetadataNotFoundError("OpenMetadata resource was not found")
        if response.status_code == 409:
            raise OpenMetadataCapabilityError("OpenMetadata reported a resource conflict")
        if response.status_code == 429 or response.status_code >= 500:
            raise OpenMetadataUnavailableError("OpenMetadata is temporarily unavailable")
        if response.status_code >= 400:
            raise OpenMetadataCapabilityError("OpenMetadata rejected the requested capability")

    def _store_cache(
        self, cache_key: str, payload: dict[str, Any], now: float
    ) -> None:
        if len(_READ_CACHE) >= 256:
            oldest_key = min(_READ_CACHE, key=lambda key: _READ_CACHE[key][0])
            _READ_CACHE.pop(oldest_key, None)
        _READ_CACHE[cache_key] = (
            now + self.settings.openmetadata_cache_ttl_seconds,
            payload,
        )
