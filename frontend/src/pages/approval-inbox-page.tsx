import { useQuery } from "@tanstack/react-query";
import { CheckSquare2, ChevronRight, Clock3, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { RequestStatusBadge } from "@/features/requests/request-status-badge";
import { apiRequest } from "@/lib/api-client";
import type { ApprovalListResponse } from "@/types/api";

export function ApprovalInboxPage() {
  const approvals = useQuery({
    queryKey: ["approvals", "inbox"],
    queryFn: () => apiRequest<ApprovalListResponse>("/approvals?status=PENDING&page_size=50"),
  });

  if (approvals.isPending) return <p className="text-sm text-slate-600">กำลังโหลดงานอนุมัติ</p>;
  if (approvals.isError) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่สามารถโหลดงานอนุมัติได้</p>;

  return (
    <div className="space-y-7">
      <header className="flex items-end justify-between border-b border-slate-200 pb-6">
        <div><p className="text-sm font-semibold text-blue-700">Approval Inbox</p><h1 className="mt-2 text-3xl font-bold text-slate-950">งานที่รอการอนุมัติ</h1><p className="mt-2 text-sm text-slate-600">ตรวจสอบคำร้องตามขอบเขตสิทธิ์ของคุณ</p></div>
        <div className="hidden items-center gap-2 text-sm text-slate-600 md:flex"><CheckSquare2 className="h-5 w-5 text-blue-700" /> {approvals.data.total} รายการ</div>
      </header>
      <div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">
        {approvals.data.items.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-600">ไม่มีงานที่รอการอนุมัติ</p> : approvals.data.items.map((item) => <Link key={item.id} to={`/approvals/${item.id}`} className="grid gap-4 px-5 py-5 transition-colors hover:bg-slate-50 md:grid-cols-[minmax(0,1fr)_auto_auto] md:items-center"><div><div className="flex flex-wrap items-center gap-3"><span className="font-mono text-xs text-slate-500">{item.request_number}</span><RequestStatusBadge status={item.request_status} /></div><h2 className="mt-2 font-semibold text-slate-950">{item.request_title}</h2><p className="mt-1 text-sm text-slate-600">{item.requester_name} · {item.department} · {item.approval_type}</p></div><div className="flex items-center gap-2 text-sm text-slate-700"><ShieldAlert className="h-4 w-4 text-amber-600" /> {item.risk_level ?? "-"} {item.risk_score ?? ""}</div><div className="flex items-center gap-2 text-xs text-slate-500">{item.due_at && <><Clock3 className="h-4 w-4" /> {new Date(item.due_at).toLocaleDateString("th-TH")}</>}<ChevronRight className="h-4 w-4 text-slate-400" /></div></Link>)}
      </div>
    </div>
  );
}
