import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.metrics import metrics

settings = get_settings()
request_logger = logging.getLogger("autogov.request")
correlation_pattern = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings.validate_runtime()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url="/docs" if settings.api_docs_enabled else None,
    redoc_url="/redoc" if settings.api_docs_enabled else None,
    openapi_url="/openapi.json" if settings.api_docs_enabled else None,
    lifespan=lifespan,
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_list)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Idempotency-Key", "X-Correlation-ID"],
)


@app.middleware("http")
async def security_and_observability(request: Request, call_next):  # type: ignore[no-untyped-def]
    supplied = request.headers.get("X-Correlation-ID", "")
    correlation_id = supplied if correlation_pattern.fullmatch(supplied) else str(uuid.uuid4())
    request.state.correlation_id = correlation_id
    started = time.perf_counter()
    status_code = 500
    try:
        response: Response = await call_next(request)
        status_code = response.status_code
    except Exception:
        duration_seconds = time.perf_counter() - started
        metrics.observe_http(request.method, "unhandled", status_code, duration_seconds)
        raise
    duration_seconds = time.perf_counter() - started
    duration_ms = round(duration_seconds * 1000)
    response.headers["X-Correlation-ID"] = correlation_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store"
    route = request.scope.get("route")
    route_template = getattr(route, "path", "unmatched")
    metrics.observe_http(request.method, str(route_template), status_code, duration_seconds)
    request_logger.info(
        json.dumps(
            {
                "event": "http_request",
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
                "correlation_id": correlation_id,
            },
            separators=(",", ":"),
        )
    )
    return response


app.include_router(api_router)
