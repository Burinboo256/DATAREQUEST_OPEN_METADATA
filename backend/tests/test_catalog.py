import httpx

from app.core.config import Settings
from app.services.catalog import CatalogCapabilityError, CatalogService


async def test_external_catalog_search_normalizes_verified_openmetadata_shape() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/search/query"
        assert request.url.params["index"] == "table_search_index"
        return httpx.Response(
            200,
            json={
                "hits": {
                    "total": {"value": 1, "relation": "eq"},
                    "hits": [
                        {
                            "_index": "table_search_index",
                            "_source": {
                                "id": "asset-id",
                                "entityType": "table",
                                "name": "encounter",
                                "displayName": "Patient Encounter",
                                "fullyQualifiedName": "service.db.schema.encounter",
                                "description": "Aggregated encounter facts",
                                "service": {"name": "warehouse"},
                                "serviceType": "Postgres",
                                "owners": [{"id": "owner-id", "name": "data-owner"}],
                                "domains": [{"id": "domain-id", "name": "clinical"}],
                                "tags": [
                                    {
                                        "tagFQN": "Classification.Confidential",
                                        "source": "Classification",
                                    }
                                ],
                                "columns": [{"name": "encounter_date"}],
                            },
                        }
                    ],
                }
            },
        )

    settings = Settings(
        openmetadata_base_url="https://metadata.example.org",
        openmetadata_mock_mode=False,
    )
    service = CatalogService(settings, httpx.MockTransport(handler))
    result = await service.search("encounter", "table", 1, 20)

    assert result.total == 1
    assert result.mode == "openmetadata"
    assert result.items[0].display_name == "Patient Encounter"
    assert result.items[0].sensitivity == "CONFIDENTIAL"
    assert result.items[0].column_count == 1


async def test_external_unverified_detail_type_uses_graceful_capability_error() -> None:
    settings = Settings(
        openmetadata_base_url="https://metadata.example.org",
        openmetadata_mock_mode=False,
    )
    service = CatalogService(settings)

    try:
        await service.detail("pipeline", "pipeline-id")
    except CatalogCapabilityError as exc:
        assert "ไม่พร้อมใช้งาน" in str(exc)
    else:
        raise AssertionError("Expected an unverified capability to be rejected")


async def test_mock_catalog_has_twenty_searchable_assets_and_details() -> None:
    service = CatalogService(Settings(openmetadata_mock_mode=True))
    result = await service.search("", None, 1, 50)

    assert result.total == 20
    detail = await service.detail(result.items[0].entity_type, result.items[0].id)
    assert detail.metadata_source == "mock"
    assert detail.quality.status == "available"


async def test_exact_filter_uses_verified_field_query_endpoint() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/search/fieldQuery"
        assert request.url.params["fieldName"] == "service.name"
        assert request.url.params["fieldValue"] == "warehouse"
        return httpx.Response(200, json={"hits": {"total": {"value": 0}, "hits": []}})

    service = CatalogService(
        Settings(
            openmetadata_base_url="https://filter.metadata.example.org",
            openmetadata_mock_mode=False,
        ),
        httpx.MockTransport(handler),
    )
    result = await service.search(
        "", "table", 1, 20, filter_field="service", filter_value="warehouse"
    )
    assert result.total == 0


async def test_lineage_and_quality_are_normalized_without_result_details() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/lineage/table/table-id":
            return httpx.Response(
                200,
                json={
                    "entity": {
                        "id": "table-id",
                        "type": "table",
                        "name": "target",
                        "fullyQualifiedName": "service.db.schema.target",
                    },
                    "nodes": [
                        {
                            "id": "source-id",
                            "type": "table",
                            "name": "source",
                            "fullyQualifiedName": "service.db.schema.source",
                        }
                    ],
                    "upstreamEdges": [
                        {
                            "fromEntity": "source-id",
                            "toEntity": "table-id",
                            "lineageDetails": {"columnsLineage": [{"toColumn": "target.id"}]},
                        }
                    ],
                    "downstreamEdges": [],
                },
            )
        assert request.url.path == "/api/v1/dataQuality/testCases"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "name": "freshness",
                        "testCaseResult": {
                            "testCaseStatus": "Failed",
                            "timestamp": 100,
                            "result": "sensitive diagnostic detail",
                        },
                    }
                ],
                "paging": {"total": 1},
            },
        )

    service = CatalogService(
        Settings(
            openmetadata_base_url="https://graph.metadata.example.org",
            openmetadata_mock_mode=False,
        ),
        httpx.MockTransport(handler),
    )
    lineage = await service.lineage("table", "table-id", 1, 1)
    quality = await service.quality("table", "service.db.schema.target")

    assert lineage.status == "available"
    assert lineage.upstream_edges[0].column_mapping_count == 1
    assert quality.failed == 1
    assert quality.recent_results[0].result is None


async def test_owner_lookup_masks_upstream_user_fields() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/users"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "user-id",
                        "name": "owner",
                        "displayName": "Data Owner",
                        "email": "must-not-be-returned@example.org",
                        "isAdmin": True,
                    }
                ],
                "paging": {"total": 1},
            },
        )

    service = CatalogService(
        Settings(
            openmetadata_base_url="https://lookup.metadata.example.org",
            openmetadata_mock_mode=False,
        ),
        httpx.MockTransport(handler),
    )
    result = await service.lookup("owners", "", 20)
    assert result.items[0].model_dump() == {
        "id": "user-id",
        "name": "owner",
        "display_name": "Data Owner",
    }
