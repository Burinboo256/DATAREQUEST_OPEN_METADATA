import uuid
from typing import Any, cast

import httpx

from app.core.config import Settings
from app.integrations.openmetadata import (
    OpenMetadataAuthenticationError,
    OpenMetadataCapabilityError,
    OpenMetadataClient,
    OpenMetadataError,
    OpenMetadataNotFoundError,
    OpenMetadataPermissionError,
    OpenMetadataUnavailableError,
)
from app.schemas.catalog import (
    CatalogAssetDetail,
    CatalogAssetSummary,
    CatalogCapabilityStatus,
    CatalogColumn,
    CatalogEntityType,
    CatalogLineageEdge,
    CatalogLineageNode,
    CatalogLineageResponse,
    CatalogLookupResponse,
    CatalogLookupType,
    CatalogQualitySummary,
    CatalogReference,
    CatalogSearchResponse,
    CatalogTag,
    CatalogTestResult,
)

ENTITY_INDEXES: dict[CatalogEntityType, str] = {
    "table": "table_search_index",
    "dashboard": "dashboard_search_index",
    "databaseSchema": "database_schema_search_index",
    "pipeline": "pipeline_search_index",
    "topic": "topic_search_index",
    "mlmodel": "mlmodel_search_index",
    "apiCollection": "api_collection_search_index",
    "apiEndpoint": "api_endpoint_search_index",
}
ENTITY_PATHS: dict[CatalogEntityType, str] = {
    "table": "tables",
    "dashboard": "dashboards",
    "databaseSchema": "databaseSchemas",
    "pipeline": "pipelines",
    "topic": "topics",
    "mlmodel": "mlmodels",
    "apiCollection": "apiCollections",
    "apiEndpoint": "apiEndpoints",
}
VERIFIED_DETAIL_TYPES: frozenset[CatalogEntityType] = frozenset(
    {"table", "dashboard", "databaseSchema"}
)
LINEAGE_TYPES: frozenset[CatalogEntityType] = frozenset(
    {"table", "dashboard", "pipeline", "topic", "mlmodel", "apiEndpoint"}
)
LOOKUP_PATHS: dict[CatalogLookupType, str] = {
    "domains": "/v1/domains",
    "owners": "/v1/users",
    "teams": "/v1/teams",
    "glossaryTerms": "/v1/glossaryTerms",
    "dataProducts": "/v1/dataProducts",
    "classifications": "/v1/classifications",
}
FILTER_FIELDS: dict[str, str] = {
    "service": "service.name",
    "database": "database.name",
    "schema": "databaseSchema.name",
    "domain": "domains.name",
    "data_product": "dataProducts.name",
    "owner": "owners.name",
    "team": "owners.name",
    "classification": "tags.tagFQN",
    "glossary_term": "tags.tagFQN",
    "tier": "tags.tagFQN",
    "certification": "certification.tagLabel",
    "sensitive": "tags.tagFQN",
}


class CatalogUnavailableError(Exception):
    pass


class CatalogCapabilityError(Exception):
    pass


def _display_name(value: dict[str, Any]) -> str:
    return str(value.get("displayName") or value.get("name") or "Unknown")


def _references(value: object) -> list[CatalogReference]:
    if not isinstance(value, list):
        return []
    return [
        CatalogReference(
            id=str(item.get("id")) if item.get("id") else None,
            name=str(item.get("fullyQualifiedName") or item.get("name") or "Unknown"),
            display_name=_display_name(item),
        )
        for item in value
        if isinstance(item, dict)
    ]


def _tags(value: object) -> list[CatalogTag]:
    if not isinstance(value, list):
        return []
    result: list[CatalogTag] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        tag_fqn = str(item.get("tagFQN") or item.get("fullyQualifiedName") or "").strip()
        if tag_fqn:
            result.append(
                CatalogTag(
                    fully_qualified_name=tag_fqn,
                    name=tag_fqn.rsplit(".", 1)[-1],
                    source=str(item.get("source")) if item.get("source") else None,
                )
            )
    return result


def _sensitivity(tags: list[CatalogTag]) -> str:
    values = " ".join(item.fully_qualified_name.lower() for item in tags)
    if any(value in values for value in ("restricted", "highly_sensitive", "phi")):
        return "RESTRICTED"
    if any(value in values for value in ("confidential", "pii", "sensitive")):
        return "CONFIDENTIAL"
    if "public" in values:
        return "PUBLIC"
    if "internal" in values:
        return "INTERNAL"
    return "UNKNOWN"


def _entity_type(value: object, index: object = None) -> CatalogEntityType:
    raw = str(value or "").lower()
    index_value = str(index or "").lower()
    candidates: tuple[tuple[CatalogEntityType, tuple[str, ...]], ...] = (
        ("databaseSchema", ("databaseschema", "database_schema")),
        ("apiCollection", ("apicollection", "api_collection")),
        ("apiEndpoint", ("apiendpoint", "api_endpoint")),
        ("mlmodel", ("mlmodel", "ml_model")),
        ("dashboard", ("dashboard",)),
        ("pipeline", ("pipeline",)),
        ("topic", ("topic",)),
        ("table", ("table",)),
    )
    for entity_type, aliases in candidates:
        if raw in aliases or any(alias in index_value for alias in aliases):
            return entity_type
    raise CatalogCapabilityError("OpenMetadata returned an unsupported entity type")


def _reference_name(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    result = value.get("displayName") or value.get("name") or value.get("fullyQualifiedName")
    return str(result) if result else None


def _summary(
    source: dict[str, Any], *, index: object = None, metadata_source: str = "openmetadata"
) -> CatalogAssetSummary:
    entity_type = _entity_type(source.get("entityType"), index)
    tags = _tags(source.get("tags"))
    columns = source.get("columns")
    certification = source.get("certification")
    certification_name = (
        _reference_name(certification)
        or (
            str(certification.get("tagLabel"))
            if isinstance(certification, dict) and certification.get("tagLabel")
            else None
        )
    )
    tier = next(
        (
            item.fully_qualified_name
            for item in tags
            if item.fully_qualified_name.lower().startswith("tier.")
        ),
        None,
    )
    return CatalogAssetSummary(
        id=str(source.get("id") or ""),
        entity_type=entity_type,
        name=str(source.get("name") or "Unknown"),
        display_name=_display_name(source),
        fully_qualified_name=str(source.get("fullyQualifiedName") or source.get("name") or ""),
        description=str(source.get("description")) if source.get("description") else None,
        service_name=_reference_name(source.get("service")),
        service_type=str(source.get("serviceType")) if source.get("serviceType") else None,
        database_name=_reference_name(source.get("database")),
        schema_name=_reference_name(source.get("databaseSchema")),
        owners=_references(source.get("owners")),
        domains=_references(source.get("domains")),
        data_products=_references(source.get("dataProducts")),
        glossary_terms=[tag for tag in tags if (tag.source or "").lower() == "glossary"],
        tags=tags,
        tier=tier,
        certification=certification_name,
        updated_at=_optional_int(source.get("updatedAt")),
        sensitivity=cast(Any, _sensitivity(tags)),
        column_count=len(columns) if isinstance(columns, list) else 0,
        metadata_source=cast(Any, metadata_source),
    )


def _optional_int(value: object) -> int | None:
    try:
        return int(value) if isinstance(value, (str, int, float)) else None
    except (TypeError, ValueError):
        return None


def _columns(value: object) -> list[CatalogColumn]:
    if not isinstance(value, list):
        return []
    return [
        CatalogColumn(
            name=str(item.get("name") or "Unknown"),
            data_type=(
                str(item.get("dataTypeDisplay") or item.get("dataType"))
                if item.get("dataTypeDisplay") or item.get("dataType")
                else None
            ),
            description=str(item.get("description")) if item.get("description") else None,
            tags=_tags(item.get("tags")),
        )
        for item in value
        if isinstance(item, dict)
    ]


def _lineage_node(value: object) -> CatalogLineageNode | None:
    if not isinstance(value, dict) or not value.get("id"):
        return None
    return CatalogLineageNode(
        id=str(value["id"]),
        entity_type=str(value.get("type") or value.get("entityType") or "unknown"),
        name=str(value.get("name") or "Unknown"),
        display_name=_display_name(value),
        fully_qualified_name=str(value.get("fullyQualifiedName") or value.get("name") or ""),
    )


def _lineage_edges(value: object) -> list[CatalogLineageEdge]:
    if not isinstance(value, list):
        return []
    result: list[CatalogLineageEdge] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        details = item.get("lineageDetails")
        details = details if isinstance(details, dict) else {}
        pipeline = details.get("pipeline")
        column_lineage = details.get("columnsLineage")
        result.append(
            CatalogLineageEdge(
                from_entity=str(item.get("fromEntity") or ""),
                to_entity=str(item.get("toEntity") or ""),
                pipeline=(
                    CatalogReference(
                        id=str(pipeline.get("id")) if pipeline.get("id") else None,
                        name=str(
                            pipeline.get("fullyQualifiedName")
                            or pipeline.get("name")
                            or "Unknown"
                        ),
                        display_name=_display_name(pipeline),
                    )
                    if isinstance(pipeline, dict)
                    else None
                ),
                column_mapping_count=(
                    len(column_lineage)
                    if isinstance(column_lineage, list)
                    else 0
                ),
            )
        )
    return result


def _test_result(value: object, include_details: bool) -> CatalogTestResult | None:
    if not isinstance(value, dict):
        return None
    latest = value.get("testCaseResult")
    latest = latest if isinstance(latest, dict) else {}
    raw_status = str(latest.get("testCaseStatus") or "Unknown")
    status = raw_status if raw_status in {"Success", "Failed", "Aborted"} else "Unknown"
    return CatalogTestResult(
        name=str(value.get("displayName") or value.get("name") or "Unnamed test"),
        status=cast(Any, status),
        timestamp=_optional_int(latest.get("timestamp")),
        result=(str(latest.get("result")) if include_details and latest.get("result") else None),
    )


class CatalogService:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.settings = settings
        self.client = OpenMetadataClient(settings, transport)

    @property
    def is_mock(self) -> bool:
        return self.settings.openmetadata_mock_mode

    async def capabilities(self) -> CatalogCapabilityStatus:
        if self.is_mock:
            version = "mock"
            mode = "mock"
        else:
            try:
                version = await self.client.version()
            except OpenMetadataError as exc:
                raise CatalogUnavailableError("OpenMetadata capabilities are unavailable") from exc
            mode = "openmetadata"
        return CatalogCapabilityStatus(
            search=True,
            pagination=True,
            detail_entity_types=(
                list(ENTITY_INDEXES) if self.is_mock else list(VERIFIED_DETAIL_TYPES)
            ),
            owners=True,
            domains=True,
            tags=True,
            columns=True,
            quality=True,
            lineage=True,
            mode=cast(Any, mode),
            verified_version=version,
            searchable_entity_types=list(ENTITY_INDEXES),
            lookup_types=list(LOOKUP_PATHS),
            exact_filter_fields=list(FILTER_FIELDS),
            quality_entity_types=["table"],
            degraded_capabilities=(
                []
                if self.is_mock or version.startswith("1.13.")
                else ["Server version differs from the verified 1.13.x inventory"]
            ),
        )

    async def search(
        self,
        query: str,
        entity_type: CatalogEntityType | None,
        page: int,
        page_size: int,
        filter_field: str | None = None,
        filter_value: str | None = None,
        cache_scope: str = "catalog",
    ) -> CatalogSearchResponse:
        if self.is_mock:
            return self._mock_search(
                query, entity_type, page, page_size, filter_field, filter_value
            )
        path = "/v1/search/query"
        params: dict[str, str | int | bool] = {
            "q": query.strip() or "*",
            "from": (page - 1) * page_size,
            "size": page_size,
        }
        if entity_type:
            params["index"] = ENTITY_INDEXES[entity_type]
        if filter_field or filter_value:
            if not filter_field or not filter_value or filter_field not in FILTER_FIELDS:
                raise CatalogCapabilityError("Catalog exact filter is invalid")
            if query.strip():
                raise CatalogCapabilityError(
                    "Keyword and exact field filter cannot be combined on this verified server"
                )
            if entity_type is None:
                raise CatalogCapabilityError(
                    "Entity type is required when applying an exact catalog filter"
                )
            path = "/v1/search/fieldQuery"
            params = {
                "fieldName": FILTER_FIELDS[filter_field],
                "fieldValue": filter_value,
                "index": ENTITY_INDEXES[entity_type],
                "from": (page - 1) * page_size,
                "size": page_size,
            }
        payload = await self._get(path, params, cache_scope)
        hits = payload.get("hits")
        if not isinstance(hits, dict) or not isinstance(hits.get("hits"), list):
            raise CatalogCapabilityError("OpenMetadata search response is unsupported")
        items = []
        for hit in hits["hits"]:
            if isinstance(hit, dict) and isinstance(hit.get("_source"), dict):
                try:
                    items.append(_summary(hit["_source"], index=hit.get("_index")))
                except CatalogCapabilityError:
                    continue
        raw_total = hits.get("total", 0)
        total = (
            int(raw_total.get("value", 0))
            if isinstance(raw_total, dict)
            else int(raw_total or 0)
        )
        return CatalogSearchResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            has_more=page * page_size < total,
            mode="openmetadata",
        )

    async def detail(
        self, entity_type: CatalogEntityType, entity_id: str, cache_scope: str = "catalog"
    ) -> CatalogAssetDetail:
        if self.is_mock:
            return self._mock_detail(entity_type, entity_id)
        if entity_type not in VERIFIED_DETAIL_TYPES:
            raise CatalogCapabilityError(
                "ข้อมูลประเภทนี้ไม่พร้อมใช้งาน: detail capability is not verified "
                "for this entity type on the installed server"
            )
        payload = await self._get(
            f"/v1/{ENTITY_PATHS[entity_type]}/{entity_id}",
            {"fields": "owners,domains,tags,columns,dataProducts"},
            cache_scope,
        )
        payload.setdefault("entityType", entity_type)
        summary = _summary(payload)
        warnings = []
        if not summary.description:
            warnings.append("Metadata does not have a description")
        if not summary.owners:
            warnings.append("Metadata does not have an owner")
        if not summary.domains:
            warnings.append("Metadata does not have a domain assignment")
        quality = await self.quality(
            entity_type,
            summary.fully_qualified_name,
            cache_scope=cache_scope,
            include_result_details=False,
        )
        return CatalogAssetDetail(
            **summary.model_dump(),
            columns=_columns(payload.get("columns")),
            warnings=warnings,
            quality=quality,
            lineage_status=("available" if entity_type in LINEAGE_TYPES else "unavailable"),
        )

    async def lineage(
        self,
        entity_type: CatalogEntityType,
        entity_id: str,
        upstream_depth: int,
        downstream_depth: int,
        cache_scope: str = "catalog",
    ) -> CatalogLineageResponse:
        if self.is_mock:
            return self._mock_lineage(entity_type, entity_id)
        if entity_type not in LINEAGE_TYPES:
            return CatalogLineageResponse(
                status="unavailable", message="Lineage is not supported for this entity type."
            )
        try:
            payload = await self._get(
                f"/v1/lineage/{entity_type}/{entity_id}",
                {"upstreamDepth": upstream_depth, "downstreamDepth": downstream_depth},
                cache_scope,
            )
        except CatalogCapabilityError:
            return CatalogLineageResponse(
                status="unavailable", message="Lineage is unavailable for this entity."
            )
        nodes = [node for item in payload.get("nodes", []) if (node := _lineage_node(item))]
        return CatalogLineageResponse(
            status="available",
            message=("Lineage graph loaded." if nodes else "No lineage is recorded."),
            entity=_lineage_node(payload.get("entity")),
            nodes=nodes,
            upstream_edges=_lineage_edges(payload.get("upstreamEdges")),
            downstream_edges=_lineage_edges(payload.get("downstreamEdges")),
        )

    async def quality(
        self,
        entity_type: CatalogEntityType,
        fully_qualified_name: str,
        *,
        cache_scope: str = "catalog",
        include_result_details: bool = False,
    ) -> CatalogQualitySummary:
        if self.is_mock:
            return self._mock_quality(entity_type)
        if entity_type != "table":
            return CatalogQualitySummary(
                status="unavailable",
                message="Data quality test cases are available only for tables.",
            )
        payload = await self._get(
            "/v1/dataQuality/testCases",
            {
                "limit": 50,
                "fields": "testDefinition,testCaseResult",
                "entityLink": f"<#E::table::{fully_qualified_name}>",
            },
            cache_scope,
        )
        records = payload.get("data")
        if not isinstance(records, list):
            raise CatalogCapabilityError("OpenMetadata quality response is unsupported")
        results = [
            item
            for record in records
            if (item := _test_result(record, include_result_details))
        ]
        return CatalogQualitySummary(
            status="available",
            message=(
                "No data quality test cases are configured."
                if not records
                else f"{len(records)} data quality test cases are configured."
            ),
            total=len(records),
            passed=sum(item.status == "Success" for item in results),
            failed=sum(item.status == "Failed" for item in results),
            aborted=sum(item.status == "Aborted" for item in results),
            recent_results=results[:10],
        )

    async def lookup(
        self,
        lookup_type: CatalogLookupType,
        query: str,
        limit: int,
        cache_scope: str = "catalog",
    ) -> CatalogLookupResponse:
        if self.is_mock:
            return self._mock_lookup(lookup_type, query, limit)
        payload = await self._get(
            LOOKUP_PATHS[lookup_type], {"limit": min(max(limit, 1), 50)}, cache_scope
        )
        records = payload.get("data")
        if not isinstance(records, list):
            raise CatalogCapabilityError("OpenMetadata lookup response is unsupported")
        normalized_query = query.strip().lower()
        items = [
            CatalogReference(
                id=str(item.get("id")) if item.get("id") else None,
                name=str(item.get("fullyQualifiedName") or item.get("name") or "Unknown"),
                display_name=_display_name(item),
            )
            for item in records
            if isinstance(item, dict)
            and (
                not normalized_query
                or normalized_query in _display_name(item).lower()
                or normalized_query
                in str(item.get("fullyQualifiedName") or item.get("name") or "").lower()
            )
        ][:limit]
        return CatalogLookupResponse(
            lookup_type=lookup_type,
            items=items,
            total=len(items),
            mode="openmetadata",
        )

    async def _get(
        self,
        path: str,
        params: dict[str, str | int | bool],
        cache_scope: str,
    ) -> dict[str, Any]:
        try:
            return await self.client.get_json(path, params, cache_scope=cache_scope)
        except (OpenMetadataAuthenticationError, OpenMetadataPermissionError) as exc:
            raise CatalogUnavailableError("OpenMetadata rejected catalog access") from exc
        except OpenMetadataNotFoundError as exc:
            raise CatalogCapabilityError("Catalog resource was not found") from exc
        except OpenMetadataCapabilityError as exc:
            raise CatalogCapabilityError(str(exc)) from exc
        except OpenMetadataUnavailableError as exc:
            raise CatalogUnavailableError("OpenMetadata catalog is unavailable") from exc

    def _mock_search(
        self,
        query: str,
        entity_type: CatalogEntityType | None,
        page: int,
        page_size: int,
        filter_field: str | None,
        filter_value: str | None,
    ) -> CatalogSearchResponse:
        normalized = query.strip().lower()
        assets = [
            item
            for item in MOCK_CATALOG
            if (entity_type is None or item.entity_type == entity_type)
            and (
                not normalized
                or normalized in item.display_name.lower()
                or normalized in item.fully_qualified_name.lower()
            )
            and _mock_filter(item, filter_field, filter_value)
        ]
        start = (page - 1) * page_size
        return CatalogSearchResponse(
            items=assets[start : start + page_size],
            total=len(assets),
            page=page,
            page_size=page_size,
            has_more=start + page_size < len(assets),
            mode="mock",
        )

    def _mock_detail(
        self, entity_type: CatalogEntityType, entity_id: str
    ) -> CatalogAssetDetail:
        asset = next(
            (
                item
                for item in MOCK_CATALOG
                if item.id == entity_id and item.entity_type == entity_type
            ),
            None,
        )
        if asset is None:
            raise CatalogCapabilityError("Catalog entity was not found")
        columns = (
            [
                CatalogColumn(name="event_date", data_type="DATE"),
                CatalogColumn(name="department_code", data_type="VARCHAR"),
                CatalogColumn(name="aggregate_metric", data_type="DECIMAL"),
            ]
            if entity_type == "table"
            else []
        )
        warnings = []
        if not asset.description:
            warnings.append("Metadata does not have a description")
        if not asset.owners:
            warnings.append("Metadata does not have an owner")
        return CatalogAssetDetail(
            **asset.model_dump(),
            columns=columns,
            warnings=warnings,
            quality=self._mock_quality(entity_type),
            lineage_status=("available" if entity_type in LINEAGE_TYPES else "unavailable"),
        )

    def _mock_quality(self, entity_type: CatalogEntityType) -> CatalogQualitySummary:
        if entity_type != "table":
            return CatalogQualitySummary(
                status="unavailable", message="No quality tests for this mock entity type."
            )
        return CatalogQualitySummary(
            status="available",
            message="2 synthetic quality tests are configured.",
            total=2,
            passed=1,
            failed=1,
            recent_results=[
                CatalogTestResult(name="row_count_positive", status="Success"),
                CatalogTestResult(name="freshness_within_sla", status="Failed"),
            ],
        )

    def _mock_lineage(
        self, entity_type: CatalogEntityType, entity_id: str
    ) -> CatalogLineageResponse:
        center = next(
            (
                item
                for item in MOCK_CATALOG
                if item.id == entity_id and item.entity_type == entity_type
            ),
            None,
        )
        if center is None or entity_type not in LINEAGE_TYPES:
            return CatalogLineageResponse(status="unavailable", message="Lineage is unavailable.")
        related = next(item for item in MOCK_CATALOG if item.id != center.id)
        center_node = CatalogLineageNode(
            id=center.id,
            entity_type=center.entity_type,
            name=center.name,
            display_name=center.display_name,
            fully_qualified_name=center.fully_qualified_name,
        )
        related_node = CatalogLineageNode(
            id=related.id,
            entity_type=related.entity_type,
            name=related.name,
            display_name=related.display_name,
            fully_qualified_name=related.fully_qualified_name,
        )
        return CatalogLineageResponse(
            status="available",
            message="Synthetic lineage graph loaded.",
            entity=center_node,
            nodes=[related_node],
            upstream_edges=[
                CatalogLineageEdge(from_entity=related.id, to_entity=center.id)
            ],
        )

    def _mock_lookup(
        self, lookup_type: CatalogLookupType, query: str, limit: int
    ) -> CatalogLookupResponse:
        values = {
            "domains": [CatalogReference(name="clinical", display_name="Clinical")],
            "owners": [CatalogReference(name="data-owner", display_name="Data Owner")],
            "teams": [CatalogReference(name="governance", display_name="Governance")],
            "glossaryTerms": [CatalogReference(name="Patient", display_name="Patient")],
            "dataProducts": [CatalogReference(name="care-insights", display_name="Care Insights")],
            "classifications": [CatalogReference(name="PII", display_name="PII")],
        }[lookup_type]
        normalized = query.strip().lower()
        items = [
            item
            for item in values
            if not normalized or normalized in item.display_name.lower()
        ]
        return CatalogLookupResponse(
            lookup_type=lookup_type,
            items=items[:limit],
            total=len(items),
            mode="mock",
        )


def _mock_filter(
    asset: CatalogAssetSummary, filter_field: str | None, filter_value: str | None
) -> bool:
    if not filter_field and not filter_value:
        return True
    if not filter_field or not filter_value or filter_field not in FILTER_FIELDS:
        raise CatalogCapabilityError("Catalog exact filter is invalid")
    target = filter_value.lower()
    values: dict[str, list[str]] = {
        "service": [asset.service_name or ""],
        "database": [asset.database_name or ""],
        "schema": [asset.schema_name or ""],
        "domain": [item.name for item in asset.domains],
        "data_product": [item.name for item in asset.data_products],
        "owner": [item.name for item in asset.owners],
        "team": [item.name for item in asset.owners],
        "classification": [item.fully_qualified_name for item in asset.tags],
        "glossary_term": [item.fully_qualified_name for item in asset.glossary_terms],
        "tier": [asset.tier or ""],
        "certification": [asset.certification or ""],
        "sensitive": [item.fully_qualified_name for item in asset.tags],
    }
    return any(value.lower() == target for value in values[filter_field])


def _mock_asset(index: int) -> CatalogAssetSummary:
    entity_types: tuple[CatalogEntityType, ...] = (
        "table",
        "table",
        "dashboard",
        "databaseSchema",
        "pipeline",
        "topic",
        "mlmodel",
        "apiCollection",
        "apiEndpoint",
    )
    entity_type = entity_types[(index - 1) % len(entity_types)]
    tags = [
        CatalogTag(
            fully_qualified_name=("PII.Sensitive" if index % 4 == 0 else "Tier.Tier2"),
            name=("Sensitive" if index % 4 == 0 else "Tier2"),
            source="Classification",
        )
    ]
    return CatalogAssetSummary(
        id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"autogov-mock-catalog-{index}")),
        entity_type=entity_type,
        name=f"asset_{index:02d}",
        display_name=f"Synthetic Catalog Asset {index:02d}",
        fully_qualified_name=f"sidata.synthetic.asset_{index:02d}",
        description=(None if index % 6 == 0 else "Synthetic metadata for offline development."),
        service_name="SiDATA Mock",
        service_type="Mock",
        database_name="synthetic_db" if entity_type == "table" else None,
        schema_name="public" if entity_type == "table" else None,
        owners=(
            []
            if index % 7 == 0
            else [CatalogReference(name="data-owner", display_name="Data Owner")]
        ),
        domains=[CatalogReference(name="clinical", display_name="Clinical")],
        data_products=[CatalogReference(name="care-insights", display_name="Care Insights")],
        tags=tags,
        tier="Tier.Tier2",
        certification=("Approved" if index % 3 == 0 else None),
        sensitivity=cast(Any, _sensitivity(tags)),
        column_count=3 if entity_type == "table" else 0,
        metadata_source="mock",
    )


MOCK_CATALOG = tuple(_mock_asset(index) for index in range(1, 21))
