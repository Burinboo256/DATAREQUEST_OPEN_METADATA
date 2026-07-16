import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Ban, CheckCircle2, Clock3, PackageCheck, Pencil, Send, ShieldAlert } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { RequestStatusBadge } from "@/features/requests/request-status-badge";
import { apiRequest } from "@/lib/api-client";
import type { RequestDetail } from "@/types/api";

export function RequestDetailPage() {
  const { requestId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const request = useQuery({
    queryKey: ["requests", "detail", requestId],
    queryFn: () => apiRequest<RequestDetail>(`/requests/${requestId}`),
    enabled: Boolean(requestId),
  });
  const cancel = useMutation({
    mutationFn: () => apiRequest(`/requests/${requestId}/cancel`, { method: "POST" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["requests"] });
      void request.refetch();
    },
  });
  const resubmit = useMutation({
    mutationFn: () => apiRequest(`/requests/${requestId}/resubmit`, { method: "POST", body: JSON.stringify({ version: request.data?.version }) }),
    onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ["requests"] }); void request.refetch(); },
  });
  const confirmReceipt = useMutation({
    mutationFn: () => apiRequest(`/requests/${requestId}/confirm-receipt`, {
      method: "POST",
      body: JSON.stringify({ version: request.data?.version }),
    }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["requests"] });
      void request.refetch();
    },
  });

  if (request.isPending) return <p className="text-sm text-slate-600">กำลังโหลดคำร้อง</p>;
  if (request.isError || !request.data) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่พบคำร้องหรือไม่มีสิทธิ์เข้าถึง</p>;
  const data = request.data;

  return (
    <div className="space-y-7">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to="/requests"><ArrowLeft className="h-4 w-4" /> กลับไปรายการคำร้อง</Link>
      <header className="flex flex-col gap-5 border-b border-slate-200 pb-6 md:flex-row md:items-end md:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-3"><span className="font-mono text-xs text-slate-500">{data.request_number}</span><RequestStatusBadge status={data.status} /></div>
          <h1 className="mt-3 text-2xl font-bold text-slate-950">{data.title || "คำร้องที่ยังไม่มีชื่อ"}</h1>
          <p className="mt-2 text-sm text-slate-600">ผู้ขอ: {data.requester_name} · {data.department}</p>
        </div>
        <div className="flex gap-2">
          {data.can_edit && <Button variant="outline" onClick={() => void navigate(`/requests/${data.id}/edit`)}><Pencil className="h-4 w-4" /> แก้ไขร่าง</Button>}
          {data.can_resubmit && <Button onClick={() => resubmit.mutate()} disabled={resubmit.isPending}><Send className="h-4 w-4" /> ส่งกลับเข้าตรวจสอบ</Button>}
          {data.can_confirm_receipt && <Button onClick={() => confirmReceipt.mutate()} disabled={confirmReceipt.isPending}><PackageCheck className="h-4 w-4" /> ยืนยันรับมอบข้อมูล</Button>}
          {data.can_report_issue && <Button variant="outline" onClick={() => void navigate(`/requests/${data.id}/issue`)}><AlertTriangle className="h-4 w-4" /> รายงานปัญหา</Button>}
          {data.can_cancel && <Button variant="outline" onClick={() => cancel.mutate()} disabled={cancel.isPending}><Ban className="h-4 w-4" /> ยกเลิก</Button>}
        </div>
      </header>

      <section className="grid gap-6 border-b border-slate-200 pb-7 md:grid-cols-2 xl:grid-cols-3">
        <Detail label="วัตถุประสงค์" value={data.business_purpose || "ยังไม่ระบุ"} />
        <Detail label="ผลลัพธ์ที่คาดหวัง" value={data.expected_outcome || "ยังไม่ระบุ"} />
        <Detail label="โครงการ" value={data.project_name || "ยังไม่ระบุ"} />
        <Detail label="รูปแบบการใช้" value={data.usage_type || "ยังไม่ระบุ"} />
        <Detail label="ประเภทการเข้าถึง" value={data.access_type || "ยังไม่ระบุ"} />
        <Detail label="ระยะเวลา" value={data.requested_start_date && data.requested_end_date ? `${data.requested_start_date} ถึง ${data.requested_end_date}` : "ยังไม่ระบุ"} />
        <Detail label="Retention" value={data.retention_period_days ? `${data.retention_period_days} วัน` : "ยังไม่ระบุ"} />
        <Detail label="ข้อมูลส่วนบุคคล" value={data.contains_personal_data ? "ใช่" : "ไม่ใช่"} />
        <Detail label="ส่งต่อภายนอก" value={data.external_sharing ? "ใช่" : "ไม่ใช่"} />
      </section>

      <section>
        <h2 className="text-lg font-bold text-slate-950">ข้อมูลที่ร้องขอ</h2>
        <div className="mt-4 divide-y divide-slate-200 border-y border-slate-200 bg-white">
          {data.assets.map((asset) => (
            <div key={asset.id} className="px-4 py-4">
              <Link className="font-semibold text-blue-700" to={`/catalog/${asset.entity_type}/${asset.entity_id}`}>{asset.display_name}</Link>
              <p className="mt-1 break-all text-xs text-slate-500">{asset.fully_qualified_name}</p>
              <p className="mt-2 text-sm text-slate-600">Columns: {asset.requested_columns.join(", ") || "ทั้งหมดตามที่อนุมัติ"}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="grid gap-6 border-y border-slate-200 py-7 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div>
          <div className="flex items-center gap-2"><ShieldAlert className="h-5 w-5 text-blue-700" /><h2 className="text-lg font-bold text-slate-950">การประเมินความเสี่ยง</h2></div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span className="text-3xl font-bold text-slate-950">{data.risk_score ?? "-"}</span>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-sm font-semibold">{data.risk_level ?? "ยังไม่ประเมิน"}</span>
            {data.estimated_review_hours && <span className="inline-flex items-center gap-1 text-sm text-slate-600"><Clock3 className="h-4 w-4" /> SLA {data.estimated_review_hours} ชม.</span>}
          </div>
          <div className="mt-4 space-y-3">
            {data.risk_reasons.length === 0 ? <p className="text-sm text-slate-600">ยังไม่มีเหตุผลความเสี่ยง</p> : data.risk_reasons.map((reason) => <div key={reason.code} className="border-l-4 border-amber-400 bg-amber-50 px-3 py-2"><p className="text-sm font-semibold text-amber-950">{reason.name} <span className="font-normal">+{reason.score}</span></p><p className="mt-1 text-xs text-amber-900">{reason.description}</p></div>)}
          </div>
        </div>
        <div>
          <h2 className="text-lg font-bold text-slate-950">สายอนุมัติ</h2>
          <div className="mt-4 space-y-2">
            {data.approvals.length === 0 ? <p className="text-sm text-slate-600">ยังไม่สร้างรายการอนุมัติ</p> : data.approvals.map((approval) => <div key={approval.id} className="flex items-center justify-between border-b border-slate-200 py-3"><div><p className="text-sm font-semibold">{approval.sequence}. {approval.approval_type}</p><p className="text-xs text-slate-500">{approval.approver_name}</p></div><span className="text-xs font-semibold text-slate-600">{approval.decision ?? approval.status}</span></div>)}
          </div>
        </div>
      </section>

      <section>
        <div className="flex items-center gap-2"><CheckCircle2 className="h-5 w-5 text-blue-700" /><h2 className="text-lg font-bold text-slate-950">ประวัติการดำเนินการ</h2></div>
        <div className="mt-4 border-l-2 border-slate-200 pl-5">
          {data.timeline.length === 0 ? <p className="text-sm text-slate-600">ยังไม่มีประวัติ</p> : data.timeline.map((event) => <div key={event.id} className="relative pb-5 last:pb-0"><span className="absolute -left-[25px] top-1 h-3 w-3 rounded-full bg-blue-600 ring-4 ring-slate-50" /><p className="text-sm font-semibold text-slate-900">{event.action}</p><p className="mt-1 text-xs text-slate-500">{event.actor_name ?? "ระบบ"} · {new Date(event.created_at).toLocaleString("th-TH")}</p></div>)}
        </div>
      </section>
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div><h2 className="text-xs font-bold uppercase text-slate-500">{label}</h2><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-800">{value}</p></div>;
}
