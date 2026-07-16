import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

const mockUser = {
  id: "10000000-0000-0000-0000-000000000001",
  email: "requester@autogov.local",
  display_name: "กิตติยา ผู้ขอข้อมูล",
  department: "ศูนย์วิเคราะห์ข้อมูล",
  role: "REQUESTER",
  roles: ["REQUESTER"],
  role_scopes: [{ role: "REQUESTER", scope_type: "GLOBAL", scope_value: "" }],
  permissions: ["catalog:read", "requests:create", "requests:read_own", "issues:report"],
  auth_mode: "mock",
};

const mockAsset = {
  id: "catalog-asset-id",
  entity_type: "table",
  name: "encounter",
  display_name: "Patient Encounter",
  fully_qualified_name: "service.db.schema.encounter",
  description: "Aggregated encounter facts",
  service_name: "warehouse",
  service_type: "Postgres",
  database_name: "analytics",
  schema_name: "clinical",
  owners: [{ id: "owner-id", name: "data-owner", display_name: "Data Owner" }],
  domains: [{ id: "domain-id", name: "clinical", display_name: "Clinical" }],
  data_products: [],
  glossary_terms: [],
  tags: [],
  tier: "Tier1",
  certification: "Gold",
  updated_at: 1710000000000,
  sensitivity: "INTERNAL",
  column_count: 1,
  metadata_source: "mock",
};

vi.stubGlobal(
  "fetch",
  vi.fn((input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const data = url.includes("/auth/config")
      ? { mock_enabled: true, oidc_enabled: false, local_enabled: true, login_path: "/api/auth/oidc/login" }
      : url.includes("/auth/mock-users")
      ? [mockUser]
      : url.includes("/auth/me")
        ? mockUser
        : url.includes("/catalog/capabilities")
          ? {
              search: true,
              pagination: true,
              detail_entity_types: ["table"],
              owners: true,
              domains: true,
              tags: true,
              columns: true,
              quality: true,
              lineage: true,
              mode: "mock",
              verified_version: "mock",
              searchable_entity_types: ["table", "dashboard", "databaseSchema"],
              lookup_types: ["domains", "owners"],
              exact_filter_fields: ["service", "domain"],
              quality_entity_types: ["table"],
              degraded_capabilities: [],
            }
          : url.includes("/lineage")
            ? {
                status: "available",
                message: "Lineage loaded",
                entity: { id: mockAsset.id, entity_type: "table", name: mockAsset.name, display_name: mockAsset.display_name, fully_qualified_name: mockAsset.fully_qualified_name },
                nodes: [
                  { id: "upstream-id", entity_type: "table", name: "source", display_name: "Source Events", fully_qualified_name: "service.db.raw.source" },
                  { id: mockAsset.id, entity_type: "table", name: mockAsset.name, display_name: mockAsset.display_name, fully_qualified_name: mockAsset.fully_qualified_name },
                ],
                upstream_edges: [{ from_entity: "upstream-id", to_entity: mockAsset.id, column_mapping_count: 0 }],
                downstream_edges: [],
              }
          : url.includes("/quality")
            ? { status: "available", message: "1 quality test", total: 1, passed: 0, failed: 1, aborted: 0, recent_results: [{ name: "row_count", status: "Failed", timestamp: 1710000000000, result: null }] }
          : url.includes("/catalog/entities")
            ? {
                ...mockAsset,
                columns: [{ name: "aggregate_metric", data_type: "DECIMAL", description: null, tags: [] }],
                warnings: [],
                quality: { status: "available", message: "1 quality test", total: 1, passed: 0, failed: 1, aborted: 0, recent_results: [] },
                lineage_status: "available",
              }
            : url.includes("/catalog/search")
              ? { items: [mockAsset], total: 1, page: 1, page_size: 20, has_more: false, mode: "mock" }
        : {
            status: "not_configured",
            available: false,
            mode: "external",
            ssl: "not_checked",
            authentication: "missing",
            version: null,
            capabilities: {},
            message: "OpenMetadata backend configuration is not set.",
          };
    return Promise.resolve(
      new Response(JSON.stringify(data), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
  }),
);

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  window.localStorage.clear();
});
