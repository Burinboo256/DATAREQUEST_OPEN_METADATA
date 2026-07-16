import time
from datetime import UTC, datetime
from typing import Any, Literal

import httpx

from app.core.config import Settings
from app.schemas.health import OpenMetadataHealth


class OpenMetadataHealthService:
    """Read-only connectivity checks for the externally managed OpenMetadata server."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport

    def _url(self, resource_path: str) -> str:
        assert self.settings.openmetadata_base_url is not None
        base = self.settings.openmetadata_base_url
        api_base = base if base.endswith("/api") else f"{base}/api"
        return f"{api_base}{resource_path}"

    def _headers(self) -> dict[str, str]:
        token = self.settings.openmetadata_api_token
        if token is None or not token.get_secret_value():
            return {"Accept": "application/json"}
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {token.get_secret_value()}",
        }

    async def check(self) -> OpenMetadataHealth:
        checked_at = datetime.now(UTC)
        if self.settings.openmetadata_mock_mode:
            return OpenMetadataHealth(
                status="mock",
                available=True,
                mode="mock",
                ssl="not_checked",
                authentication="mock",
                version="mock",
                capabilities={"version": True, "tables_read": True},
                checked_at=checked_at,
                latency_ms=0,
                message="OpenMetadata mock mode is active for offline development.",
            )

        if self.settings.openmetadata_base_url is None:
            return OpenMetadataHealth(
                status="not_configured",
                available=False,
                mode="external",
                ssl="not_checked",
                authentication="missing",
                capabilities={"version": False, "tables_read": False},
                checked_at=checked_at,
                message="OpenMetadata backend configuration is not set.",
            )

        started = time.perf_counter()
        ssl_status: Literal["verified", "disabled", "not_applicable", "not_checked"] = (
            "not_applicable"
            if self.settings.openmetadata_base_url.startswith("http://")
            else "verified" if self.settings.openmetadata_verify_ssl else "disabled"
        )
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.openmetadata_timeout_seconds,
                verify=self.settings.openmetadata_verify_ssl,
                transport=self.transport,
            ) as client:
                version_response = await client.get(
                    self._url("/v1/system/version"), headers=self._headers()
                )
                if version_response.status_code == 401:
                    return self._failure(
                        "unauthorized", "invalid", ssl_status, checked_at, started,
                        "OpenMetadata rejected the configured credential.",
                    )
                version_response.raise_for_status()
                version_payload: dict[str, Any] = version_response.json()

                table_response = await client.get(
                    self._url("/v1/tables"),
                    headers=self._headers(),
                    params={"limit": 1},
                )
                if table_response.status_code == 401:
                    return self._failure(
                        "unauthorized", "invalid", ssl_status, checked_at, started,
                        "OpenMetadata rejected the configured credential.",
                        version=str(version_payload.get("version") or "unknown"),
                    )
                if table_response.status_code == 403:
                    return OpenMetadataHealth(
                        status="limited",
                        available=True,
                        mode="external",
                        ssl=ssl_status,
                        authentication="limited",
                        version=str(version_payload.get("version") or "unknown"),
                        revision=self._optional_string(version_payload.get("revision")),
                        capabilities={"version": True, "tables_read": False},
                        checked_at=checked_at,
                        latency_ms=self._latency(started),
                        message="Credential is accepted but cannot list tables.",
                    )
                table_response.raise_for_status()
                table_payload: dict[str, Any] = table_response.json()
                if not isinstance(table_payload.get("data"), list) or not isinstance(
                    table_payload.get("paging"), dict
                ):
                    raise ValueError("Unsupported OpenMetadata table-list response")
                token = self.settings.openmetadata_api_token
                has_token = token is not None and bool(token.get_secret_value())
                return OpenMetadataHealth(
                    status="ok",
                    available=True,
                    mode="external",
                    ssl=ssl_status,
                    authentication="verified" if has_token else "anonymous",
                    version=str(version_payload.get("version") or "unknown"),
                    revision=self._optional_string(version_payload.get("revision")),
                    capabilities={"version": True, "tables_read": True},
                    checked_at=checked_at,
                    latency_ms=self._latency(started),
                    message="OpenMetadata read-only connectivity check succeeded.",
                )
        except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError):
            return self._failure(
                "unavailable", "not_checked", "not_checked", checked_at, started,
                "OpenMetadata could not be reached from the backend.",
            )
        except (httpx.HTTPStatusError, ValueError):
            return self._failure(
                "unavailable", "not_checked", ssl_status, checked_at, started,
                "OpenMetadata returned an unsupported or invalid health response.",
            )

    def _failure(
        self,
        status: str,
        authentication: str,
        ssl: str,
        checked_at: datetime,
        started: float,
        message: str,
        version: str | None = None,
    ) -> OpenMetadataHealth:
        return OpenMetadataHealth(
            status=status,  # type: ignore[arg-type]
            available=False,
            mode="external",
            ssl=ssl,  # type: ignore[arg-type]
            authentication=authentication,  # type: ignore[arg-type]
            version=version,
            capabilities={"version": version is not None, "tables_read": False},
            checked_at=checked_at,
            latency_ms=self._latency(started),
            message=message,
        )

    @staticmethod
    def _latency(started: float) -> int:
        return round((time.perf_counter() - started) * 1000)

    @staticmethod
    def _optional_string(value: object) -> str | None:
        return None if value is None else str(value)
