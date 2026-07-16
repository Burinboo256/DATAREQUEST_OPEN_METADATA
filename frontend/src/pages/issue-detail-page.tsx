import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, Download, FilePenLine, Search } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/role-switcher";
import { apiRequest, apiUrl } from "@/lib/api-client";
import type { DataIssue, IssueAssignee, IssueAttachment } from "@/types/api";

export function IssueDetailPage() {
  const { issueId = "" } = useParams();
  const queryClient = useQueryClient();
  const user = useCurrentUser();
  const canManage = user.data?.permissions.includes("issues:manage") ?? false;
  const [notes, setNotes] = useState("");
  const [rootCause, setRootCause] = useState("");
  const [resolution, setResolution] = useState("");
  const [proposal, setProposal] = useState("");
  const [priority, setPriority] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const issue = useQuery({
    queryKey: ["issues", issueId],
    queryFn: () => apiRequest<DataIssue>(`/issues/${issueId}`),
    enabled: Boolean(issueId),
  });
  const assignees = useQuery({
    queryKey: ["issues", "assignees"],
    queryFn: () => apiRequest<IssueAssignee[]>("/issues/assignees"),
    enabled: canManage,
  });
  const attachments = useQuery({
    queryKey: ["issues", issueId, "attachments"],
    queryFn: () => apiRequest<IssueAttachment[]>(`/issues/${issueId}/attachments`),
    enabled: Boolean(issueId),
  });
  const mutate = useMutation({
    mutationFn: ({ path, body, method = "POST" }: { path: string; body: Record<string, unknown>; method?: string }) =>
      apiRequest(`/issues/${issueId}${path}`, { method, body: JSON.stringify(body) }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["issues"] });
      void issue.refetch();
    },
  });

  if (issue.isPending) return <p className="text-sm text-slate-600">กำลังโหลดปัญหา</p>;
  if (issue.isError || !issue.data) return <p className="text-sm text-red-700">ไม่พบปัญหาหรือไม่มีสิทธิ์เข้าถึง</p>;
  const data = issue.data;
  const patchIssue = (body: Record<string, unknown>) => mutate.mutate({
    path: "",
    method: "PATCH",
    body: { version: data.version, ...body },
  });

  return (
    <div className="space-y-7">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to="/issues">
        <ArrowLeft className="h-4 w-4" /> กลับไปรายการปัญหา
      </Link>
      <header className="border-b border-slate-200 pb-6">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-xs text-slate-500">{data.request_number}</span>
          <span className="text-xs font-semibold text-slate-600">{data.status}</span>
          <span className="text-xs font-semibold text-amber-700">{data.severity} / {data.priority}</span>
        </div>
        <h1 className="mt-3 text-2xl font-bold">{data.title}</h1>
        <p className="mt-2 text-sm text-slate-600">รายงานโดย {data.reporter_name} · {data.asset_name ?? "ทั้งคำร้อง"}</p>
      </header>

      <div className={canManage ? "grid gap-7 lg:grid-cols-[minmax(0,1fr)_380px]" : "max-w-4xl"}>
        <section className="space-y-5">
          <Block title="รายละเอียด" value={data.description} />
          <Block title="ผลที่คาดหวัง" value={data.expected_result ?? "ไม่ระบุ"} />
          <Block title="ผลที่พบจริง" value={data.actual_result ?? "ไม่ระบุ"} />
          <Block title="บันทึกการตรวจสอบ" value={data.investigation_notes ?? "ยังไม่มี"} />
          <Block title="Root cause" value={data.root_cause ?? "ยังไม่ระบุ"} />
          <Block title="Resolution" value={data.resolution ?? "ยังไม่ระบุ"} />
          <section>
            <h2 className="text-sm font-bold">ไฟล์แนบ</h2>
            <div className="mt-3 divide-y divide-slate-200 border-y border-slate-200">
              {attachments.data?.length ? attachments.data.map((item) => (
                <a key={item.id} className="flex items-center justify-between gap-4 py-3 text-sm text-blue-700" href={apiUrl(item.download_url)}>
                  <span className="truncate">{item.filename}</span>
                  <span className="flex shrink-0 items-center gap-2 text-xs"><Download className="h-4 w-4" /> {(item.size / 1024).toFixed(1)} KB</span>
                </a>
              )) : <p className="py-3 text-sm text-slate-500">ไม่มีไฟล์แนบ</p>}
            </div>
          </section>
        </section>

        {canManage && (
          <aside className="border-l border-slate-200 pl-6">
            <h2 className="font-bold">Steward actions</h2>
            <label className="mt-4 block text-sm font-semibold">ผู้รับผิดชอบ
              <select className="mt-2 w-full border border-slate-300 p-2" value={assigneeId || data.assigned_steward_id || ""} onChange={(event) => setAssigneeId(event.target.value)}>
                {assignees.data?.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>)}
              </select>
            </label>
            <label className="mt-4 block text-sm font-semibold">Priority
              <select className="mt-2 w-full border border-slate-300 p-2" value={priority || data.priority} onChange={(event) => setPriority(event.target.value)}>
                <option>LOW</option><option>NORMAL</option><option>HIGH</option><option>URGENT</option>
              </select>
            </label>
            <Button className="mt-3 w-full" variant="outline" onClick={() => patchIssue({ assigned_steward_id: assigneeId || data.assigned_steward_id, priority: priority || data.priority })}>
              บันทึกผู้รับผิดชอบและ priority
            </Button>
            <textarea className="mt-5 min-h-24 w-full border border-slate-300 p-3 text-sm" placeholder="บันทึกการตรวจสอบ" value={notes} onChange={(event) => setNotes(event.target.value)} />
            {data.status === "OPEN" && (
              <Button className="mt-3 w-full" onClick={() => patchIssue({ status: "INVESTIGATING", investigation_notes: notes || "เริ่มตรวจสอบ" })}>
                <Search className="h-4 w-4" /> เริ่มตรวจสอบ
              </Button>
            )}
            {data.status !== "RESOLVED" && (
              <>
                <input className="mt-5 w-full border border-slate-300 p-2 text-sm" placeholder="Root cause" value={rootCause} onChange={(event) => setRootCause(event.target.value)} />
                <textarea className="mt-3 min-h-20 w-full border border-slate-300 p-3 text-sm" placeholder="Resolution" value={resolution} onChange={(event) => setResolution(event.target.value)} />
                <Button className="mt-3 w-full" onClick={() => window.confirm("ยืนยันการแก้ไขและแจ้งผู้ร้องขอ?") && mutate.mutate({ path: "/resolve", body: { version: data.version, root_cause: rootCause, resolution, metadata_update_required: Boolean(proposal), close_request: false } })} disabled={!rootCause || !resolution}>
                  <CheckCircle2 className="h-4 w-4" /> บันทึกการแก้ไข
                </Button>
              </>
            )}
            {data.requested_asset_id && (
              <>
                <textarea className="mt-5 min-h-20 w-full border border-slate-300 p-3 text-sm" placeholder="เสนอคำอธิบาย metadata ใหม่" value={proposal} onChange={(event) => setProposal(event.target.value)} />
                <Button variant="outline" className="mt-3 w-full" onClick={() => mutate.mutate({ path: "/metadata-proposals", body: { change_type: "DESCRIPTION", current_value: {}, proposed_value: { description: proposal }, justification: notes || "แก้ไขจาก issue" } })} disabled={!proposal}>
                  <FilePenLine className="h-4 w-4" /> สร้าง Metadata Proposal
                </Button>
              </>
            )}
            {mutate.isError && <p className="mt-3 text-sm text-red-700">ไม่สามารถบันทึกการดำเนินการได้</p>}
          </aside>
        )}
      </div>
    </div>
  );
}

function Block({ title, value }: { title: string; value: string }) {
  return <div className="border-b border-slate-200 pb-4"><h2 className="text-sm font-bold">{title}</h2><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-700">{value}</p></div>;
}
