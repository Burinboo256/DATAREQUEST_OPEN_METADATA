import asyncio
import time
from urllib.parse import urlparse

import httpx

from app.core.config import Settings
from app.core.metrics import metrics
from app.schemas.health import ComponentHealth
from app.services.attachments import AttachmentValidationError, configured_scanner
from app.services.local_auth import EmailDeliveryError, SmtpEmailSender


async def oidc_probe(
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ComponentHealth:
    if not settings.oidc_enabled:
        return ComponentHealth(status="disabled", message="OIDC is not enabled")
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=settings.oidc_timeout_seconds,
            verify=settings.oidc_verify_ssl,
            transport=transport,
        ) as client:
            response = await client.get(
                f"{settings.oidc_issuer_url}/.well-known/openid-configuration",
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict) or payload.get("issuer") != settings.oidc_issuer_url:
            raise ValueError("OIDC issuer mismatch")
        required = ("authorization_endpoint", "token_endpoint", "jwks_uri")
        if any(
            not isinstance(payload.get(name), str)
            or urlparse(str(payload[name])).scheme != "https"
            for name in required
        ):
            raise ValueError("OIDC discovery endpoints must use HTTPS")
    except (httpx.HTTPError, ValueError):
        metrics.set_integration("oidc", False)
        metrics.increment_failure("oidc")
        return ComponentHealth(
            status="unavailable",
            latency_ms=_elapsed_ms(started),
            message="OIDC discovery validation failed",
        )
    metrics.set_integration("oidc", True)
    return ComponentHealth(
        status="ok",
        latency_ms=_elapsed_ms(started),
        message="OIDC discovery and HTTPS endpoints verified",
    )


async def scanner_probe(settings: Settings) -> ComponentHealth:
    if settings.malware_scanner_mode != "http" or not settings.malware_scanner_url:
        return ComponentHealth(status="disabled", message="HTTP malware scanner is not enabled")
    started = time.perf_counter()
    try:
        result = await asyncio.to_thread(
            configured_scanner(settings).scan,
            b"SiDataReq scanner health probe",
        )
        if result != "CLEAN":
            raise AttachmentValidationError("Scanner probe was not clean")
    except AttachmentValidationError:
        metrics.set_integration("scanner", False)
        return ComponentHealth(
            status="unavailable",
            latency_ms=_elapsed_ms(started),
            message="Malware scanner probe failed",
        )
    metrics.set_integration("scanner", True)
    return ComponentHealth(
        status="ok",
        latency_ms=_elapsed_ms(started),
        message="Malware scanner accepted the clean probe",
    )


async def smtp_probe(settings: Settings) -> ComponentHealth:
    if not settings.local_auth_enabled:
        return ComponentHealth(status="disabled", message="Local authentication is not enabled")
    started = time.perf_counter()
    try:
        await asyncio.to_thread(SmtpEmailSender(settings).health_check)
    except EmailDeliveryError:
        metrics.set_integration("smtp", False)
        return ComponentHealth(
            status="unavailable",
            latency_ms=_elapsed_ms(started),
            message="SMTP connection, TLS, authentication, or NOOP failed",
        )
    metrics.set_integration("smtp", True)
    return ComponentHealth(
        status="ok",
        latency_ms=_elapsed_ms(started),
        message="SMTP TLS, authentication, and NOOP verified without sending mail",
    )


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
