import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Ban, Check, PackageCheck, Play, Send } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { RequestStatusBadge } from "@/features/requests/request-status-badge";
import { apiRequest } from "@/lib/api-client";
import type { ProvisioningTask } from "@/types/api";

const deliveryTypes = [
  ["DATABASE_ROLE", "Database role"],
  ["BI_REPORT_ACCESS", "BI report access"],
  ["SECURE_TRANSFER", "Secure transfer"],
  ["API_ACCESS", "API access"],
  ["DATA_EXTRACT", "Data extract"],
  ["SANDBOX_ACCESS", "Sandbox access"],
  ["MASKED_DATASET", "Masked dataset"],
] as const;

export function ProvisioningDetailPage() {
  const { taskId = "" } = useParams();
  const queryClient = useQueryClient();
  const [deliveryMethod, setDeliveryMethod] = useState("SECURE_TRANSFER");
  const [location, setLocation] = useState("");
  const [startAt, setStartAt] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const [databaseRole, setDatabaseRole] = useState("");
  const [resourceReference, setResourceReference] = useState("");
  const [notes, setNotes] = useState("");
  const task = useQuery({
    queryKey: ["provisioning", taskId],
    queryFn: () => apiRequest<ProvisioningTask>(`/provisioning/${taskId}`),
    enabled: Boolean(taskId),
  });
  const action = useMutation({
    mutationFn: ({ path, body }: { path: string; body: Record<string, unknown> }) =>
      apiRequest(`/provisioning/${taskId}${path}`, {
        method: path ? "POST" : "PATCH",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["provisioning"] });
      void task.refetch();
    },
  });

  if (task.isPending) return <p className="text-sm text-slate-600">กำลังโหลดงานจัดเตรียม</p>;
  if (task.isError || !task.data) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่พบงานหรือไม่มีสิทธิ์เข้าถึง</p>;
  const data = task.data;
  const deliveryConfig = {
    database_role: databaseRole || null,
    resource_reference: resourceReference || null,
  };
  const patch = (status: string, extra: Record<string, unknown> = {}) => action.mutate({
    path: "",
    body: {
      version: data.version,
      status,
      delivery_method: deliveryMethod,
      access_start_at: startAt ? new Date(startAt).toISOString() : data.access_start_at,
      access_expires_at: expiresAt ? new Date(expiresAt).toISOString() : data.access_expires_at,
      technical_conditions: notes || data.technical_conditions,
      delivery_config: deliveryConfig,
      ...extra,
    },
  });

  return (
    <div className="space-y-7">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to="/provisioning">
        <ArrowLeft className="h-4 w-4" /> กลับไปคิวจัดเตรียม
      </Link>
      <header className="border-b border-slate-200 pb-6">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-xs text-slate-500">{data.request_number}</span>
          <RequestStatusBadge status={data.request_status} />
          <span className="text-xs font-semibold text-slate-600">{data.status}</span>
        </div>
        <h1 className="mt-3 text-2xl font-bold">{data.request_title}</h1>
        <p className="mt-2 text-sm text-slate-600">ผู้ขอ: {data.requester_name} · ผู้รับผิดชอบ: {data.assignee_name ?? "ยังไม่มอบหมาย"}</p>
      </header>
      <div className="grid gap-7 lg:grid-cols-[minmax(0,1fr)_380px]">
        <section className="grid gap-5 md:grid-cols-2">
          <Field label="ประเภทงาน" value={data.task_type} />
          <Field label="วิธีส่งมอบ" value={data.delivery_method ?? "ยังไม่ระบุ"} />
          <Field label="วันเริ่ม" value={data.access_start_at?.slice(0, 10) ?? "ยังไม่ระบุ"} />
          <Field label="วันหมดอายุ" value={data.access_expires_at?.slice(0, 10) ?? "ยังไม่ระบุ"} />
          <Field label="เงื่อนไขทางเทคนิค" value={data.technical_conditions ?? "ไม่มี"} />
          <Field label="ผลตรวจสอบ" value={data.validation_result ?? "ยังไม่ตรวจสอบ"} />
          <Field label="หลักฐาน" value={data.completion_evidence ?? "ยังไม่มี"} />
          <Field label="สถานที่ส่งมอบ" value={data.delivery_location ?? "ยังไม่ส่งมอบ"} />
        </section>
        <aside className="border-l border-slate-200 pl-6">
          <h2 className="font-bold">ดำเนินการ</h2>
          <label className="mt-4 block text-sm font-semibold">วิธีส่งมอบ
            <select className="mt-2 w-full border border-slate-300 p-2" value={deliveryMethod} onChange={(event) => setDeliveryMethod(event.target.value)}>
              {deliveryTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <label className="text-sm font-semibold">เริ่มใช้<input type="datetime-local" className="mt-2 w-full border border-slate-300 p-2 text-sm" value={startAt} onChange={(event) => setStartAt(event.target.value)} /></label>
            <label className="text-sm font-semibold">หมดอายุ<input type="datetime-local" className="mt-2 w-full border border-slate-300 p-2 text-sm" value={expiresAt} onChange={(event) => setExpiresAt(event.target.value)} /></label>
          </div>
          <label className="mt-4 block text-sm font-semibold">Database role<input className="mt-2 w-full border border-slate-300 p-2 text-sm" value={databaseRole} onChange={(event) => setDatabaseRole(event.target.value)} /></label>
          <label className="mt-4 block text-sm font-semibold">Report / resource reference<input className="mt-2 w-full border border-slate-300 p-2 text-sm" value={resourceReference} onChange={(event) => setResourceReference(event.target.value)} /></label>
          <label className="mt-4 block text-sm font-semibold">สถานที่หรือ reference<input className="mt-2 w-full border border-slate-300 p-2 text-sm" value={location} onChange={(event) => setLocation(event.target.value)} /></label>
          <label className="mt-4 block text-sm font-semibold">หมายเหตุทางเทคนิค<textarea className="mt-2 min-h-24 w-full border border-slate-300 p-2 text-sm" value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
          <div className="mt-5 grid gap-2">
            {(["TODO", "BLOCKED", "FAILED"] as const).includes(data.status as "TODO") && <Button onClick={() => patch("IN_PROGRESS")} disabled={action.isPending}><Play className="h-4 w-4" /> เริ่มจัดเตรียม</Button>}
            {data.status === "IN_PROGRESS" && <>
              <Button onClick={() => window.confirm("ยืนยันว่าตรวจสอบการเข้าถึงแล้ว?") && action.mutate({ path: "/complete", body: { version: data.version, validation_result: notes || "Access verified", completion_evidence: location || resourceReference || "Internal evidence reference", completion_notes: notes || null } })} disabled={action.isPending}><Check className="h-4 w-4" /> ตรวจสอบเสร็จ</Button>
              <Button variant="outline" onClick={() => patch("BLOCKED", { blocked_reason: notes || "Waiting for required information" })} disabled={action.isPending}><Ban className="h-4 w-4" /> ระงับงาน</Button>
            </>}
            {data.status === "READY" && <Button onClick={() => window.confirm("ยืนยันการส่งมอบข้อมูล?") && action.mutate({ path: "/deliver", body: { version: data.version, delivery_location: location || "Secure internal portal", completion_evidence: notes || resourceReference || "Delivery evidence reference", completion_notes: notes || null } })} disabled={action.isPending}><Send className="h-4 w-4" /> บันทึกการส่งมอบ</Button>}
            {data.status === "DELIVERED" && <div className="flex items-center gap-2 bg-emerald-50 p-3 text-sm text-emerald-800"><PackageCheck className="h-5 w-5" /> รอผู้ขอยืนยันรับข้อมูล</div>}
          </div>
          {action.isError && <p className="mt-3 text-sm text-red-700">ไม่สามารถบันทึกการดำเนินการได้</p>}
        </aside>
      </div>
    </div>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return <div className="border-b border-slate-200 pb-4"><h2 className="text-xs font-bold uppercase text-slate-500">{label}</h2><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-800">{value}</p></div>;
}
