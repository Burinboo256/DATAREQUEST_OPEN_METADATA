from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ApplicationHealth(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    checked_at: datetime


class DatabaseHealth(BaseModel):
    status: Literal["ok", "unavailable"]
    checked_at: datetime


class OpenMetadataHealth(BaseModel):
    status: Literal["ok", "mock", "not_configured", "unavailable", "unauthorized", "limited"]
    available: bool
    mode: Literal["external", "mock"]
    ssl: Literal["verified", "disabled", "not_applicable", "not_checked"]
    authentication: Literal[
        "verified", "anonymous", "missing", "invalid", "limited", "mock", "not_checked"
    ]
    version: str | None = None
    revision: str | None = None
    capabilities: dict[str, bool]
    checked_at: datetime
    latency_ms: int | None = None
    message: str


class ComponentHealth(BaseModel):
    status: Literal["ok", "unavailable", "disabled"]
    message: str
    latency_ms: int | None = None


class IntegrationHealth(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    components: dict[str, ComponentHealth]
    checked_at: datetime
