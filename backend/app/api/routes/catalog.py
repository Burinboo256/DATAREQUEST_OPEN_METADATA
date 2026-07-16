from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies import require_permission
from app.core.config import Settings, get_settings
from app.schemas.auth import AuthUser
from app.schemas.catalog import (
    CatalogAssetDetail,
    CatalogCapabilityStatus,
    CatalogEntityType,
    CatalogLineageResponse,
    CatalogLookupResponse,
    CatalogLookupType,
    CatalogQualitySummary,
    CatalogSearchResponse,
)
from app.services.authorization import CATALOG_READ
from app.services.catalog import CatalogCapabilityError, CatalogService, CatalogUnavailableError

router = APIRouter(prefix="/catalog", tags=["catalog"])
CatalogReader = Annotated[AuthUser, Depends(require_permission(CATALOG_READ))]


def _cache_scope(user: AuthUser) -> str:
    return f"catalog:{user.id}:{user.role.value}"


def get_catalog_service(settings: Annotated[Settings, Depends(get_settings)]) -> CatalogService:
    return CatalogService(settings)


@router.get("/capabilities", response_model=CatalogCapabilityStatus)
async def catalog_capabilities(
    _user: CatalogReader,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> CatalogCapabilityStatus:
    try:
        return await service.capabilities()
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog capabilities are temporarily unavailable",
        ) from exc


@router.get("/search", response_model=CatalogSearchResponse)
async def search_catalog(
    user: CatalogReader,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    q: Annotated[str, Query(max_length=200)] = "",
    entity_type: Annotated[CatalogEntityType | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    filter_field: Annotated[str | None, Query(max_length=80)] = None,
    filter_value: Annotated[str | None, Query(max_length=255)] = None,
) -> CatalogSearchResponse:
    try:
        return await service.search(
            q,
            entity_type,
            page,
            page_size,
            filter_field,
            filter_value,
            cache_scope=_cache_scope(user),
        )
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog is temporarily unavailable",
        ) from exc
    except CatalogCapabilityError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get("/entities/{entity_type}/{entity_id}", response_model=CatalogAssetDetail)
async def catalog_entity_detail(
    entity_type: CatalogEntityType,
    entity_id: str,
    user: CatalogReader,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> CatalogAssetDetail:
    try:
        return await service.detail(
            entity_type, entity_id, cache_scope=_cache_scope(user)
        )
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog is temporarily unavailable",
        ) from exc
    except CatalogCapabilityError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/lookups/{lookup_type}", response_model=CatalogLookupResponse)
async def catalog_lookup(
    lookup_type: CatalogLookupType,
    user: CatalogReader,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> CatalogLookupResponse:
    try:
        return await service.lookup(
            lookup_type, q, limit, cache_scope=_cache_scope(user)
        )
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog lookup is temporarily unavailable",
        ) from exc
    except CatalogCapabilityError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get(
    "/entities/{entity_type}/{entity_id}/lineage",
    response_model=CatalogLineageResponse,
)
async def catalog_entity_lineage(
    entity_type: CatalogEntityType,
    entity_id: str,
    user: CatalogReader,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    upstream_depth: Annotated[int, Query(ge=0, le=3)] = 1,
    downstream_depth: Annotated[int, Query(ge=0, le=3)] = 1,
) -> CatalogLineageResponse:
    try:
        return await service.lineage(
            entity_type,
            entity_id,
            upstream_depth,
            downstream_depth,
            cache_scope=_cache_scope(user),
        )
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog lineage is temporarily unavailable",
        ) from exc


@router.get(
    "/entities/{entity_type}/{entity_id}/quality",
    response_model=CatalogQualitySummary,
)
async def catalog_entity_quality(
    entity_type: CatalogEntityType,
    entity_id: str,
    user: CatalogReader,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> CatalogQualitySummary:
    scope = _cache_scope(user)
    try:
        detail = await service.detail(entity_type, entity_id, cache_scope=scope)
        return await service.quality(
            entity_type,
            detail.fully_qualified_name,
            cache_scope=scope,
            include_result_details="governance:read" in user.permissions,
        )
    except CatalogUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Catalog quality is temporarily unavailable",
        ) from exc
    except CatalogCapabilityError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
