"""Compatibility facade for the Phase 5 catalog integration."""

from app.services.catalog_v5 import (
    FILTER_FIELDS,
    MOCK_CATALOG,
    CatalogCapabilityError,
    CatalogService,
    CatalogUnavailableError,
)

__all__ = [
    "FILTER_FIELDS",
    "MOCK_CATALOG",
    "CatalogCapabilityError",
    "CatalogService",
    "CatalogUnavailableError",
]
