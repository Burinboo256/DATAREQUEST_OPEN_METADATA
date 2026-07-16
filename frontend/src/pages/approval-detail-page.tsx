import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Info, ShieldAlert, X } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { RequestStatusBadge } from "@/features/requests/request-status-badge";
import { apiRequest } from "@/lib/api-client";
import type { ApprovalDetail } from "@/types/api";

export function ApprovalDetailPage() {
  const { approvalId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [comments, setComments] = useState("");
  const [conditions, setConditions] = useState("");
  const detail = useQuery({ queryKey: ["approvals", "detail", approvalId], queryFn: () => apiRequest<ApprovalDetail>(`/approvals/${approvalId}`), enabled: Boolean(approvalId) });
  const decision = useMutation({
    mutationFn: (action: "approve" | "reject" | "request-information") => apiRequest(`/approvals/${approvalId}/${action}`, { method: "POST", body: JSON.stringify({ version: detail.data?.request.version, comments: comments || null, conditions: conditions ? { notes: conditions } : {} }) }),
    onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ["approvals"] }); void queryClient.invalidateQueries({ queryKey: ["requests"] }); void navigate("/approvals"); },
  });

  if (detail.isPending) return <p className="text-sm text-slate-600">กำลังโหลดรายละเอียดการอนุมัติ</p>;
  if (detail.isError || !detail.data) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่พบรายการอนุมัติหรือไม่มีสิทธิ์เข้าถึง</p>;
  const data = detail.data;

  return <div className="space-y-7"><Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to="/approvals"><ArrowLeft className="h-4 w-4" /> กลับไปงานอนุมัติ</Link><header className="border-b border-slate-200 pb-6"><div className="flex flex-wrap items-center gap-3"><span className="font-mono text-xs text-slate-500">{data.request.request_number}</span><RequestStatusBadge status={data.request.status} /><span className="text-xs text-slate-500">ขั้นที่ {data.approval.sequence} · {data.approval.approval_type}</span></div><h1 className="mt-3 text-2xl font-bold text-slate-950">{data.request.title}</h1><p className="mt-2 text-sm text-slate-600">ผู้ขอ: {data.request.requester_name} · {data.request.department}</p></header><div className="grid gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(280px,0.6fr)]"><section className="space-y-6"><Panel title="วัตถุประสงค์" value={data.request.business_purpose} /><Panel title="ผลลัพธ์ที่คาดหวัง" value={data.request.expected_outcome ?? "ยังไม่ระบุ"} /><div><h2 className="text-lg font-bold">ข้อมูลที่ร้องขอ</h2><div className="mt-3 divide-y divide-slate-200 border-y border-slate-200">{data.request.assets.map((asset) => <div key={asset.id} className="px-4 py-4"><p className="font-semibold">{asset.display_name}</p><p className="mt-1 text-xs text-slate-500">{asset.fully_qualified_name}</p><p className="mt-2 text-sm text-slate-600">Columns: {asset.requested_columns.join(", ") || "ทั้งหมด"}</p></div>)}</div></div></section><aside className="space-y-5"><div className="border border-slate-200 bg-white p-5"><div className="flex items-center gap-2"><ShieldAlert className="h-5 w-5 text-amber-600" /><h2 className="font-bold">Risk assessment</h2></div><p className="mt-4 text-3xl font-bold">{data.risk?.score ?? "-"}</p><p className="text-sm font-semibold text-slate-600">{data.risk?.level ?? "ยังไม่ประเมิน"}</p>{data.risk?.reasons.map((reason) => <p key={reason.code} className="mt-3 text-xs leading-5 text-slate-600">{reason.name}: +{reason.score}</p>)}</div>{data.can_decide && <div className="border border-slate-200 bg-white p-5"><h2 className="font-bold">บันทึกการตัดสินใจ</h2><textarea className="mt-3 min-h-24 w-full border border-slate-300 p-3 text-sm" placeholder="Comment (จำเป็นเมื่อ reject หรือขอข้อมูลเพิ่ม)" value={comments} onChange={(event) => setComments(event.target.value)} /><textarea className="mt-3 min-h-20 w-full border border-slate-300 p-3 text-sm" placeholder="เงื่อนไขการอนุมัติ (ถ้ามี)" value={conditions} onChange={(event) => setConditions(event.target.value)} /><div className="mt-4 grid gap-2"><Button onClick={() => decision.mutate("approve")} disabled={decision.isPending}><Check className="h-4 w-4" /> อนุมัติ</Button><Button variant="outline" onClick={() => decision.mutate("request-information")} disabled={decision.isPending}><Info className="h-4 w-4" /> ขอข้อมูลเพิ่ม</Button><Button variant="outline" onClick={() => decision.mutate("reject")} disabled={decision.isPending}><X className="h-4 w-4" /> ไม่อนุมัติ</Button></div>{decision.isError && <p className="mt-3 text-sm text-red-700">ไม่สามารถบันทึกการตัดสินใจได้</p>}</div>}</aside></div></div>;
}

function Panel({ title, value }: { title: string; value: string }) { return <div><h2 className="text-lg font-bold">{title}</h2><p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-slate-700">{value}</p></div>; }
