import { useQuery } from "@tanstack/react-query";
import { BrainCircuit, Braces, Check, Database, LayoutDashboard, Plus, Search, Workflow } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { BasketPanel } from "@/features/catalog/basket-panel";
import { useBasket } from "@/features/catalog/basket-context";
import { apiRequest } from "@/lib/api-client";
import type { CatalogAsset, CatalogCapabilities, CatalogEntityType, CatalogSearchResponse } from "@/types/api";

const entityFilters: Array<{ value: CatalogEntityType | ""; label: string }> = [
  { value: "", label: "ทั้งหมด" },
  { value: "table", label: "ตาราง" },
  { value: "dashboard", label: "แดชบอร์ด" },
  { value: "databaseSchema", label: "สคีมา" },
  { value: "pipeline", label: "ไปป์ไลน์" },
  { value: "topic", label: "ท็อปปิก" },
  { value: "mlmodel", label: "ML Models" },
  { value: "apiCollection", label: "API Collections" },
  { value: "apiEndpoint", label: "API Endpoints" },
];

const exactFilters = [
  ["", "ไม่ใช้ตัวกรองแบบตรงค่า"], ["service", "Service"], ["database", "Database"],
  ["schema", "Schema"], ["domain", "Domain"], ["data_product", "Data product"],
  ["owner", "Owner"], ["team", "Team"], ["classification", "Classification"],
  ["glossary_term", "Glossary term"], ["tier", "Tier"],
  ["certification", "Certification"], ["sensitive", "Sensitive-data tag"],
] as const;

function searchPath(query: string, entityType: string, page: number, field: string, value: string) {
  const params = new URLSearchParams({ q: query, page: String(page), page_size: "20" });
  if (entityType) params.set("entity_type", entityType);
  if (field && value) {
    params.set("filter_field", field);
    params.set("filter_value", value);
  }
  return `/catalog/search?${params.toString()}`;
}

export function CatalogPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = searchParams.get("q") ?? "";
  const entityType = searchParams.get("entity_type") ?? "";
  const page = Number(searchParams.get("page") ?? "1");
  const filterField = searchParams.get("filter_field") ?? "";
  const filterValue = searchParams.get("filter_value") ?? "";
  const [input, setInput] = useState(query);
  const [facetField, setFacetField] = useState(filterField);
  const [facetValue, setFacetValue] = useState(filterValue);
  const search = useQuery({
    queryKey: ["catalog", "search", query, entityType, page, filterField, filterValue],
    queryFn: () => apiRequest<CatalogSearchResponse>(searchPath(query, entityType, page, filterField, filterValue)),
  });
  const capabilities = useQuery({
    queryKey: ["catalog", "capabilities"],
    queryFn: () => apiRequest<CatalogCapabilities>("/catalog/capabilities"),
  });

  function updateSearch(nextQuery: string, nextType: string, nextPage = 1, field = filterField, value = filterValue) {
    const params = new URLSearchParams();
    if (nextQuery) params.set("q", nextQuery);
    if (nextType) params.set("entity_type", nextType);
    if (nextPage > 1) params.set("page", String(nextPage));
    if (field && value) {
      params.set("filter_field", field);
      params.set("filter_value", value);
    }
    setSearchParams(params);
  }

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><p className="text-sm font-semibold text-blue-700">Data Catalog</p><h1 className="mt-1 text-2xl font-bold">ค้นหาข้อมูล</h1></div>
          {capabilities.data?.verified_version && <span className="font-mono text-xs text-slate-500">OpenMetadata {capabilities.data.verified_version}</span>}
        </div>
        <p className="mt-2 text-sm text-slate-600">ค้นหา metadata ที่ผ่านการกำกับดูแลผ่าน SiDataReq backend</p>
      </header>

      <form className="grid gap-3 lg:grid-cols-[minmax(240px,1fr)_220px_minmax(200px,320px)_auto]" onSubmit={(event) => {
        event.preventDefault();
        updateSearch(facetField ? "" : input.trim(), entityType, 1, facetField, facetValue.trim());
      }}>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-3 h-5 w-5 text-slate-400" />
          <input value={input} onChange={(event) => setInput(event.target.value)} disabled={Boolean(facetField)} className="h-11 w-full border border-slate-300 bg-white pl-10 pr-3 text-sm disabled:bg-slate-100" placeholder="ชื่อ ตาราง หรือคำอธิบาย" aria-label="ค้นหา Data Catalog" />
        </div>
        <select className="h-11 border border-slate-300 bg-white px-3 text-sm" value={facetField} onChange={(event) => { setFacetField(event.target.value); if (event.target.value) setInput(""); }} aria-label="Exact metadata filter">
          {exactFilters.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <input className="h-11 border border-slate-300 bg-white px-3 text-sm disabled:bg-slate-100" value={facetValue} onChange={(event) => setFacetValue(event.target.value)} disabled={!facetField} placeholder="ค่าชื่อแบบเต็ม" aria-label="ค่าตัวกรองแบบตรงค่า" />
        <Button type="submit" disabled={Boolean(facetField && (!facetValue || !entityType))}>ค้นหา</Button>
      </form>

      <div className="flex gap-1 overflow-x-auto border-b border-slate-200" aria-label="ประเภทข้อมูล">
        {entityFilters.map((filter) => (
          <button key={filter.value} className={`h-10 shrink-0 border-b-2 px-3 text-sm font-semibold ${entityType === filter.value ? "border-blue-700 text-blue-700" : "border-transparent text-slate-600"}`} onClick={() => updateSearch(query, filter.value, 1, filterField, filterValue)}>{filter.label}</button>
        ))}
      </div>

      {capabilities.data?.degraded_capabilities.map((message) => <p key={message} className="border-l-4 border-amber-500 bg-amber-50 px-4 py-3 text-sm text-amber-900">{message}</p>)}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section className="min-w-0" aria-live="polite">
          <div className="mb-3 flex items-center justify-between"><p className="text-sm text-slate-600">{search.data ? `พบ ${search.data.total.toLocaleString()} รายการ` : "กำลังค้นหา"}</p>{search.data && <Badge className={search.data.mode === "mock" ? "border-amber-300 bg-amber-50" : "border-emerald-300 bg-emerald-50"}>{search.data.mode === "mock" ? "OFFLINE MOCK" : "OPENMETADATA"}</Badge>}</div>
          {search.isError && <div className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่สามารถค้นหา Catalog ด้วยเงื่อนไขนี้ได้</div>}
          {search.data?.items.length === 0 && <div className="border-y border-slate-200 py-14 text-center text-sm text-slate-500">ไม่พบ metadata ที่ตรงกับเงื่อนไข</div>}
          <div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">
            {search.data?.items.map((asset) => <CatalogResult key={asset.id} asset={asset} detailAvailable={capabilities.data?.detail_entity_types.includes(asset.entity_type) ?? false} />)}
          </div>
          {search.data && search.data.total > search.data.page_size && <div className="mt-5 flex items-center justify-between"><Button variant="outline" disabled={page <= 1} onClick={() => updateSearch(query, entityType, page - 1, filterField, filterValue)}>ก่อนหน้า</Button><span className="text-sm text-slate-600">หน้า {page}</span><Button variant="outline" disabled={!search.data.has_more} onClick={() => updateSearch(query, entityType, page + 1, filterField, filterValue)}>ถัดไป</Button></div>}
        </section>
        <div className="xl:sticky xl:top-24"><BasketPanel /></div>
      </div>
    </div>
  );
}

function CatalogResult({ asset, detailAvailable }: { asset: CatalogAsset; detailAvailable: boolean }) {
  const basket = useBasket();
  const selected = basket.has(asset.id);
  const Icon = asset.entity_type === "dashboard" ? LayoutDashboard : asset.entity_type === "pipeline" ? Workflow : asset.entity_type === "mlmodel" ? BrainCircuit : asset.entity_type === "apiCollection" || asset.entity_type === "apiEndpoint" ? Braces : Database;
  return (
    <article className="grid gap-4 px-4 py-5 md:grid-cols-[minmax(0,1fr)_auto] md:items-center">
      <div className="flex min-w-0 gap-3"><div className="grid h-10 w-10 shrink-0 place-items-center rounded-md bg-slate-100"><Icon className="h-5 w-5" /></div><div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><Link className="font-bold hover:text-blue-700" to={`/catalog/${asset.entity_type}/${asset.id}`}>{asset.display_name}</Link><Badge className="border-slate-300 bg-slate-50">{asset.entity_type}</Badge><SensitivityBadge value={asset.sensitivity} /></div><p className="mt-1 break-all text-xs text-slate-500">{asset.fully_qualified_name}</p><p className="mt-2 line-clamp-2 text-sm leading-6 text-slate-600">{asset.description ?? "ยังไม่มีคำอธิบาย metadata"}</p><p className="mt-2 text-xs text-slate-500">เจ้าของ: {asset.owners[0]?.display_name ?? "ยังไม่ระบุ"} | Domain: {asset.domains[0]?.display_name ?? "ยังไม่ระบุ"}</p></div></div>
      <Button variant={selected ? "outline" : "default"} disabled={!detailAvailable} onClick={() => selected ? basket.remove(asset.id) : basket.add(asset)} title={detailAvailable ? undefined : "ยังไม่ยืนยัน detail capability สำหรับข้อมูลประเภทนี้"}>{selected ? <Check className="h-4 w-4" /> : <Plus className="h-4 w-4" />}{selected ? "เลือกแล้ว" : "เพิ่ม"}</Button>
    </article>
  );
}

export function SensitivityBadge({ value }: { value: CatalogAsset["sensitivity"] }) {
  const style = value === "RESTRICTED" ? "border-red-300 bg-red-50 text-red-800" : value === "CONFIDENTIAL" ? "border-amber-300 bg-amber-50 text-amber-900" : "border-slate-300 bg-slate-50 text-slate-700";
  return <Badge className={style}>{value}</Badge>;
}
