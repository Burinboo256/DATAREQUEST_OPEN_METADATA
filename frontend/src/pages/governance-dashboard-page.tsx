import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BarChart3, Building2, ClipboardList } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { GovernanceMetrics } from "@/types/api";

export function GovernanceDashboardPage() {
  const dashboard = useQuery({
    queryKey: ["governance", "metrics"],
    queryFn: () => apiRequest<GovernanceMetrics>("/dashboard/metrics"),
  });

  if (dashboard.isPending) return <p className="text-sm text-slate-600">Loading governance metrics</p>;
  if (dashboard.isError) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">Unable to load governance metrics.</p>;

  return (
    <div className="space-y-8">
      <header className="border-b border-slate-200 pb-6">
        <div className="flex items-center gap-2 text-blue-700"><BarChart3 className="h-5 w-5" /><span className="text-sm font-semibold">Governance Operations</span></div>
        <h1 className="mt-2 text-3xl font-bold">Governance dashboard</h1>
        <p className="mt-2 text-sm text-slate-600">Operational totals and quality signals calculated from SiDataReq workflow records.</p>
      </header>

      <section className="grid gap-px overflow-hidden border border-slate-200 bg-slate-200 sm:grid-cols-2 xl:grid-cols-4">
        {dashboard.data.metrics.map((metric) => (
          <div key={metric.key} className="min-h-36 bg-white p-5">
            <p className="text-xs font-bold uppercase text-slate-500">{metric.label}</p>
            <p className="mt-3 text-3xl font-bold text-slate-950">{Number.isInteger(metric.value) ? metric.value : metric.value.toFixed(1)}</p>
            <p className="mt-3 text-xs leading-5 text-slate-600">{metric.definition}</p>
          </div>
        ))}
      </section>

      <section className="grid gap-8 xl:grid-cols-3">
        <Breakdown icon={ClipboardList} title="Requests by status" items={dashboard.data.requests_by_status} />
        <Breakdown icon={AlertTriangle} title="Issues by category" items={dashboard.data.issues_by_category} />
        <Breakdown icon={Building2} title="Requests by department" items={dashboard.data.requests_by_department} />
      </section>
    </div>
  );
}

function Breakdown({ icon: Icon, title, items }: { icon: typeof ClipboardList; title: string; items: Array<{ key: string; count: number }> }) {
  const maximum = Math.max(1, ...items.map((item) => item.count));
  return (
    <section>
      <div className="flex items-center gap-2 border-b border-slate-200 pb-3"><Icon className="h-5 w-5 text-blue-700" /><h2 className="font-bold">{title}</h2></div>
      <div className="mt-4 space-y-4">
        {items.length === 0 ? <p className="text-sm text-slate-500">No records</p> : items.map((item) => (
          <div key={item.key}>
            <div className="flex justify-between gap-4 text-sm"><span className="truncate font-medium">{item.key}</span><span className="font-mono text-slate-600">{item.count}</span></div>
            <div className="mt-2 h-2 bg-slate-200"><div className="h-full bg-blue-600" style={{ width: `${Math.max(3, (item.count / maximum) * 100)}%` }} /></div>
          </div>
        ))}
      </div>
    </section>
  );
}
