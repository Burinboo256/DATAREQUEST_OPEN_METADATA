import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowRight, Check, Plus } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useBasket } from "@/features/catalog/basket-context";
import { apiRequest } from "@/lib/api-client";
import { SensitivityBadge } from "@/pages/catalog-page";
import type { CatalogAssetDetail, CatalogEntityType, CatalogLineage, CatalogQuality } from "@/types/api";

export function CatalogDetailPage() {
  const params = useParams<{ entityType: CatalogEntityType; entityId: string }>();
  const basket = useBasket();
  const basePath = `/catalog/entities/${params.entityType ?? "table"}/${params.entityId ?? ""}`;
  const enabled = Boolean(params.entityType && params.entityId);
  const detail = useQuery({
    queryKey: ["catalog", "detail", params.entityType, params.entityId],
    queryFn: () => apiRequest<CatalogAssetDetail>(basePath),
    enabled,
  });
  const lineage = useQuery({
    queryKey: ["catalog", "lineage", params.entityType, params.entityId],
    queryFn: () => apiRequest<CatalogLineage>(`${basePath}/lineage?upstream_depth=2&downstream_depth=2`),
    enabled,
  });
  const quality = useQuery({
    queryKey: ["catalog", "quality", params.entityType, params.entityId],
    queryFn: () => apiRequest<CatalogQuality>(`${basePath}/quality`),
    enabled,
  });

  if (detail.isPending) return <p className="text-sm text-slate-600">กำลังโหลด metadata</p>;
  if (detail.isError || !detail.data) {
    return (
      <div className="border border-amber-300 bg-amber-50 p-6 text-amber-900">
        <h1 className="font-bold">ข้อมูลนี้ยังไม่พร้อมใช้งาน</h1>
        <p className="mt-2 text-sm">ยังไม่รองรับ detail capability สำหรับข้อมูลประเภทนี้</p>
        <Link className="mt-4 inline-block text-sm font-semibold underline" to="/catalog">กลับไป Catalog</Link>
      </div>
    );
  }
  const asset = detail.data;
  const selected = basket.has(asset.id);

  return (
    <div className="space-y-8">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to="/catalog"><ArrowLeft className="h-4 w-4" /> กลับไป Catalog</Link>
      <header className="flex flex-col gap-5 border-b border-slate-200 pb-6 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap gap-2"><Badge>{asset.entity_type}</Badge><SensitivityBadge value={asset.sensitivity} />{asset.tier && <Badge>{asset.tier}</Badge>}{asset.certification && <Badge>{asset.certification}</Badge>}</div>
          <h1 className="mt-3 text-2xl font-bold text-slate-950 md:text-3xl">{asset.display_name}</h1>
          <p className="mt-2 break-all text-sm text-slate-500">{asset.fully_qualified_name}</p>
        </div>
        <Button variant={selected ? "outline" : "default"} onClick={() => selected ? basket.remove(asset.id) : basket.add(asset)}>{selected ? <Check className="h-4 w-4" /> : <Plus className="h-4 w-4" />}{selected ? "อยู่ในรายการแล้ว" : "เพิ่มในคำร้อง"}</Button>
      </header>

      {asset.warnings.length > 0 && <div className="border-l-4 border-amber-500 bg-amber-50 px-4 py-3 text-sm text-amber-900">{asset.warnings.map((warning) => <p key={warning} className="flex items-center gap-2"><AlertTriangle className="h-4 w-4 shrink-0" /> {warning}</p>)}</div>}

      <section className="grid gap-x-8 gap-y-6 border-b border-slate-200 pb-8 md:grid-cols-2 lg:grid-cols-4">
        <MetadataBlock title="คำอธิบาย" value={asset.description ?? "ยังไม่มีคำอธิบาย"} />
        <MetadataBlock title="เจ้าของข้อมูล" value={references(asset.owners)} />
        <MetadataBlock title="Domain" value={references(asset.domains)} />
        <MetadataBlock title="Service" value={[asset.service_name, asset.service_type].filter(Boolean).join(" | ") || "Not assigned"} />
        <MetadataBlock title="Database / Schema" value={[asset.database_name, asset.schema_name].filter(Boolean).join(" / ") || "Not applicable"} />
        <MetadataBlock title="Data products" value={references(asset.data_products)} />
        <MetadataBlock title="Glossary terms" value={asset.glossary_terms.map((item) => item.name).join(", ") || "ยังไม่ระบุ"} />
        <MetadataBlock title="อัปเดต metadata ล่าสุด" value={formatTimestamp(asset.updated_at)} />
      </section>

      <QualitySection quality={quality.data ?? asset.quality} loading={quality.isPending} failed={quality.isError} />
      <LineageSection lineage={lineage.data} loading={lineage.isPending} failed={lineage.isError} />

      <section>
        <div className="mb-4 flex items-center justify-between"><h2 className="text-lg font-bold text-slate-950">คอลัมน์</h2><span className="text-sm text-slate-500">{asset.columns.length} รายการ</span></div>
        {asset.columns.length ? (
          <div className="overflow-x-auto border-y border-slate-200 bg-white">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Description</th><th className="px-4 py-3">Tags</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{asset.columns.map((column) => <tr key={column.name}><td className="px-4 py-3 font-semibold text-slate-900">{column.name}</td><td className="px-4 py-3 text-slate-600">{column.data_type ?? "-"}</td><td className="px-4 py-3 text-slate-600">{column.description ?? "No description"}</td><td className="px-4 py-3 text-slate-600">{column.tags.map((tag) => tag.name).join(", ") || "-"}</td></tr>)}</tbody>
            </table>
          </div>
        ) : <p className="border-y border-slate-200 py-8 text-center text-sm text-slate-500">ข้อมูลนี้ไม่มี metadata ระดับคอลัมน์</p>}
      </section>
    </div>
  );
}

function QualitySection({ quality, loading, failed }: { quality: CatalogQuality; loading: boolean; failed: boolean }) {
  return (
    <section className="border-b border-slate-200 pb-8">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3"><h2 className="text-lg font-bold text-slate-950">คุณภาพข้อมูล</h2>{quality.status === "available" && <Badge>{quality.total} tests</Badge>}</div>
      {loading ? <p className="text-sm text-slate-500">กำลังโหลดผลตรวจคุณภาพ</p> : failed || quality.status !== "available" ? <p className="text-sm text-slate-600">{quality.message}</p> : <>
        <div className="grid max-w-2xl grid-cols-2 gap-4 sm:grid-cols-4"><Metric label="Passed" value={quality.passed} tone="text-emerald-700" /><Metric label="Failed" value={quality.failed} tone="text-red-700" /><Metric label="Aborted" value={quality.aborted} tone="text-amber-700" /><Metric label="Total" value={quality.total} tone="text-slate-900" /></div>
        {quality.recent_results.length > 0 && <div className="mt-5 divide-y divide-slate-200 border-y border-slate-200">{quality.recent_results.map((result) => <div key={`${result.name}-${result.timestamp ?? "latest"}`} className="grid gap-1 py-3 text-sm sm:grid-cols-[minmax(0,1fr)_100px_180px]"><span className="font-semibold">{result.name}</span><span>{result.status}</span><span className="text-slate-500">{formatTimestamp(result.timestamp)}</span></div>)}</div>}
      </>}
    </section>
  );
}

function LineageSection({ lineage, loading, failed }: { lineage?: CatalogLineage; loading: boolean; failed: boolean }) {
  if (loading) return <section className="border-b border-slate-200 pb-8"><h2 className="text-lg font-bold">สายสัมพันธ์ข้อมูล</h2><p className="mt-3 text-sm text-slate-500">กำลังโหลด lineage</p></section>;
  if (failed || !lineage || lineage.status !== "available") return <section className="border-b border-slate-200 pb-8"><h2 className="text-lg font-bold">สายสัมพันธ์ข้อมูล</h2><p className="mt-3 text-sm text-slate-600">{lineage?.message ?? "Lineage ยังไม่พร้อมใช้งาน"}</p></section>;
  const nodes = new Map(lineage.nodes.map((node) => [node.id, node]));
  const upstream = lineage.upstream_edges.map((edge) => nodes.get(edge.from_entity)).filter(Boolean);
  const downstream = lineage.downstream_edges.map((edge) => nodes.get(edge.to_entity)).filter(Boolean);
  return (
    <section className="border-b border-slate-200 pb-8">
      <div className="mb-4 flex items-center justify-between"><h2 className="text-lg font-bold text-slate-950">สายสัมพันธ์ข้อมูล</h2><span className="text-sm text-slate-500">{upstream.length} upstream | {downstream.length} downstream</span></div>
      {upstream.length + downstream.length === 0 ? <p className="text-sm text-slate-600">ยังไม่มี lineage edge สำหรับข้อมูลนี้</p> : <div className="grid items-stretch gap-3 md:grid-cols-[1fr_auto_1fr_auto_1fr]">
        <NodeList title="Upstream" nodes={upstream} /><ArrowRight className="m-auto hidden h-5 w-5 text-slate-400 md:block" />
        <div className="border-2 border-blue-600 bg-blue-50 p-4"><p className="text-xs font-bold uppercase text-blue-700">Current asset</p><p className="mt-2 break-all text-sm font-semibold">{lineage.entity?.display_name ?? lineage.entity?.name}</p></div>
        <ArrowRight className="m-auto hidden h-5 w-5 text-slate-400 md:block" /><NodeList title="Downstream" nodes={downstream} />
      </div>}
    </section>
  );
}

function NodeList({ title, nodes }: { title: string; nodes: Array<{ id: string; display_name: string; fully_qualified_name: string } | undefined> }) {
  return <div className="border border-slate-200 p-4"><p className="text-xs font-bold uppercase text-slate-500">{title}</p>{nodes.length ? nodes.map((node) => node && <div key={node.id} className="mt-3"><p className="text-sm font-semibold">{node.display_name}</p><p className="break-all text-xs text-slate-500">{node.fully_qualified_name}</p></div>) : <p className="mt-3 text-sm text-slate-500">None</p>}</div>;
}

function Metric({ label, value, tone }: { label: string; value: number; tone: string }) { return <div><p className="text-xs font-bold uppercase text-slate-500">{label}</p><p className={`mt-1 text-2xl font-bold ${tone}`}>{value}</p></div>; }
function MetadataBlock({ title, value }: { title: string; value: string }) { return <div><h2 className="text-xs font-bold uppercase text-slate-500">{title}</h2><p className="mt-2 text-sm leading-6 text-slate-800">{value}</p></div>; }
function references(items: Array<{ display_name: string }>) { return items.map((item) => item.display_name).join(", ") || "ยังไม่ระบุ"; }
function formatTimestamp(value: number | null) { return value ? new Intl.DateTimeFormat("th-TH", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "ไม่มีข้อมูล"; }
