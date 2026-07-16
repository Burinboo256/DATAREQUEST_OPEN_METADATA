import hmac
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.metrics import metrics
from app.database.session import get_db
from app.schemas.health import (
    ApplicationHealth,
    ComponentHealth,
    DatabaseHealth,
    IntegrationHealth,
    OpenMetadataHealth,
)
from app.services.openmetadata import OpenMetadataHealthService
from app.services.operational import oidc_probe, scanner_probe, smtp_probe

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=ApplicationHealth)
def application_health(settings: Annotated[Settings, Depends(get_settings)]) -> ApplicationHealth:
    return ApplicationHealth(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        checked_at=datetime.now(UTC),
    )


@router.get("/database", response_model=DatabaseHealth)
def database_health(database: Annotated[Session, Depends(get_db)]) -> DatabaseHealth:
    try:
        database.execute(text("SELECT 1"))
        result = "ok"
    except SQLAlchemyError:
        result = "unavailable"
    return DatabaseHealth(status=result, checked_at=datetime.now(UTC))  # type: ignore[arg-type]


@router.get("/openmetadata", response_model=OpenMetadataHealth)
async def openmetadata_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpenMetadataHealth:
    return await OpenMetadataHealthService(settings).check()


@router.get("/integrations", response_model=IntegrationHealth)
async def integration_health(
    settings: Annotated[Settings, Depends(get_settings)],
    database: Annotated[Session, Depends(get_db)],
) -> IntegrationHealth:
    components: dict[str, ComponentHealth] = {}
    try:
        database.execute(text("SELECT 1"))
        components["database"] = ComponentHealth(status="ok", message="Database query succeeded")
        metrics.set_integration("database", True)
    except SQLAlchemyError:
        components["database"] = ComponentHealth(
            status="unavailable", message="Database query failed"
        )
        metrics.set_integration("database", False)

    openmetadata = await OpenMetadataHealthService(settings).check()
    components["openmetadata"] = ComponentHealth(
        status="ok" if openmetadata.status == "ok" else "unavailable",
        message=openmetadata.message,
        latency_ms=openmetadata.latency_ms,
    )
    metrics.set_integration("openmetadata", openmetadata.status == "ok")
    components["oidc"] = await oidc_probe(settings)
    components["smtp"] = await smtp_probe(settings)
    components["scanner"] = await scanner_probe(settings)

    required = ["database", "openmetadata", "scanner"]
    if settings.oidc_enabled:
        required.append("oidc")
    if settings.local_auth_enabled:
        required.append("smtp")
    failed = [name for name in required if components[name].status != "ok"]
    overall: Literal["ok", "degraded", "unavailable"] = (
        "ok" if not failed else "unavailable"
    )
    if settings.is_development and failed:
        overall = "degraded"
    return IntegrationHealth(
        status=overall,
        components=components,
        checked_at=datetime.now(UTC),
    )


@router.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
def prometheus_metrics(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> PlainTextResponse:
    if not settings.metrics_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    token = settings.metrics_token
    if token is not None or not settings.is_development:
        expected = f"Bearer {token.get_secret_value()}" if token is not None else ""
        if not hmac.compare_digest(authorization or "", expected):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")
    return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")
