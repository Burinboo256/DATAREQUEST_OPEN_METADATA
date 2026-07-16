from typing import Literal

from pydantic import BaseModel, Field

CatalogEntityType = Literal[
    "table",
    "dashboard",
    "databaseSchema",
    "pipeline",
    "topic",
    "mlmodel",
    "apiCollection",
    "apiEndpoint",
]
CatalogLookupType = Literal[
    "domains",
    "owners",
    "teams",
    "glossaryTerms",
    "dataProducts",
    "classifications",
]


class CatalogReference(BaseModel):
    id: str | None = None
    name: str
    display_name: str


class CatalogTag(BaseModel):
    fully_qualified_name: str
    name: str
    source: str | None = None


class CatalogColumn(BaseModel):
    name: str
    data_type: str | None = None
    description: str | None = None
    tags: list[CatalogTag] = Field(default_factory=list)


class CatalogAssetSummary(BaseModel):
    id: str
    entity_type: CatalogEntityType
    name: str
    display_name: str
    fully_qualified_name: str
    description: str | None = None
    service_name: str | None = None
    service_type: str | None = None
    database_name: str | None = None
    schema_name: str | None = None
    owners: list[CatalogReference] = Field(default_factory=list)
    domains: list[CatalogReference] = Field(default_factory=list)
    data_products: list[CatalogReference] = Field(default_factory=list)
    glossary_terms: list[CatalogTag] = Field(default_factory=list)
    tags: list[CatalogTag] = Field(default_factory=list)
    tier: str | None = None
    certification: str | None = None
    updated_at: int | None = None
    sensitivity: Literal["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED", "UNKNOWN"]
    column_count: int = 0
    metadata_source: Literal["openmetadata", "mock"]


class CatalogSearchResponse(BaseModel):
    items: list[CatalogAssetSummary]
    total: int
    page: int
    page_size: int
    has_more: bool
    mode: Literal["openmetadata", "mock"]


class CatalogQualitySummary(BaseModel):
    status: Literal["available", "not_verified", "unavailable"]
    message: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    aborted: int = 0
    recent_results: list["CatalogTestResult"] = Field(default_factory=list)


class CatalogTestResult(BaseModel):
    name: str
    status: Literal["Success", "Failed", "Aborted", "Unknown"]
    timestamp: int | None = None
    result: str | None = None


class CatalogAssetDetail(CatalogAssetSummary):
    columns: list[CatalogColumn] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    quality: CatalogQualitySummary
    lineage_status: Literal["available", "not_verified", "unavailable"] = "not_verified"


class CatalogLineageNode(BaseModel):
    id: str
    entity_type: str
    name: str
    display_name: str
    fully_qualified_name: str


class CatalogLineageEdge(BaseModel):
    from_entity: str
    to_entity: str
    pipeline: CatalogReference | None = None
    column_mapping_count: int = 0


class CatalogLineageResponse(BaseModel):
    status: Literal["available", "unavailable"]
    message: str
    entity: CatalogLineageNode | None = None
    nodes: list[CatalogLineageNode] = Field(default_factory=list)
    upstream_edges: list[CatalogLineageEdge] = Field(default_factory=list)
    downstream_edges: list[CatalogLineageEdge] = Field(default_factory=list)


class CatalogLookupResponse(BaseModel):
    lookup_type: CatalogLookupType
    items: list[CatalogReference]
    total: int
    mode: Literal["openmetadata", "mock"]


class CatalogCapabilityStatus(BaseModel):
    search: bool
    pagination: bool
    detail_entity_types: list[CatalogEntityType]
    owners: bool
    domains: bool
    tags: bool
    columns: bool
    quality: bool
    lineage: bool
    mode: Literal["openmetadata", "mock"]
    verified_version: str | None = None
    searchable_entity_types: list[CatalogEntityType] = Field(default_factory=list)
    lookup_types: list[CatalogLookupType] = Field(default_factory=list)
    exact_filter_fields: list[str] = Field(default_factory=list)
    quality_entity_types: list[CatalogEntityType] = Field(default_factory=list)
    degraded_capabilities: list[str] = Field(default_factory=list)
