import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Send } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api-client";
import type { RequestDetail } from "@/types/api";

const issueCategories = [
  ["INCORRECT_DATA", "ข้อมูลไม่ถูกต้อง"],
  ["INCOMPLETE_DATA", "ข้อมูลไม่ครบ"],
  ["OUTDATED_DATA", "ข้อมูลล้าสมัย"],
  ["DUPLICATE_DATA", "ข้อมูลซ้ำ"],
  ["DEFINITION_UNCLEAR", "นิยามไม่ชัดเจน"],
  ["ACCESS_DENIED", "ไม่มีสิทธิ์เข้าถึง"],
  ["PERFORMANCE_PROBLEM", "ปัญหาประสิทธิภาพ"],
  ["MISSING_FIELDS", "ฟิลด์ข้อมูลหาย"],
  ["SENSITIVE_DATA_CONCERN", "ข้อกังวลข้อมูลอ่อนไหว"],
  ["OTHER", "อื่น ๆ"],
] as const;

export function IssueCreatePage() {
  const { requestId = "" } = useParams();
  const navigate = useNavigate();
  const request = useQuery({
    queryKey: ["requests", "detail", requestId],
    queryFn: () => apiRequest<RequestDetail>(`/requests/${requestId}`),
    enabled: Boolean(requestId),
  });
  const [assetId, setAssetId] = useState("");
  const [category, setCategory] = useState("INCORRECT_DATA");
  const [severity, setSeverity] = useState("MEDIUM");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [expected, setExpected] = useState("");
  const [actual, setActual] = useState("");
  const [blocked, setBlocked] = useState(false);
  const [attachment, setAttachment] = useState<File | null>(null);
  const submit = useMutation({
    mutationFn: async () => {
      const issue = await apiRequest<{ id: string }>("/issues", {
        method: "POST",
        body: JSON.stringify({
          request_id: requestId,
          requested_asset_id: assetId || null,
          category,
          severity,
          title,
          description,
          expected_result: expected || null,
          actual_result: actual || null,
          observed_at: new Date().toISOString(),
          work_blocked: blocked,
        }),
      });
      if (attachment) {
        await apiRequest(`/issues/${issue.id}/attachments`, {
          method: "POST",
          body: JSON.stringify({
            filename: attachment.name,
            mime_type: attachment.type || "text/plain",
            content_base64: await fileAsBase64(attachment),
          }),
        });
      }
      return issue;
    },
    onSuccess: (data) => void navigate(`/steward/issues/${data.id}`),
  });

  if (request.isPending) return <p className="text-sm text-slate-600">กำลังโหลดคำร้อง</p>;
  if (request.isError || !request.data) return <p className="text-sm text-red-700">ไม่พบคำร้อง</p>;

  return (
    <div className="mx-auto max-w-3xl space-y-7">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to={`/requests/${requestId}`}>
        <ArrowLeft className="h-4 w-4" /> กลับไปคำร้อง
      </Link>
      <header className="border-b border-slate-200 pb-6">
        <p className="font-mono text-xs text-slate-500">{request.data.request_number}</p>
        <h1 className="mt-2 text-3xl font-bold">รายงานปัญหาข้อมูล</h1>
        <p className="mt-2 text-sm text-slate-600">{request.data.title}</p>
      </header>
      <div className="grid gap-5 md:grid-cols-2">
        <Label title="ข้อมูลที่เกี่ยวข้อง">
          <select className="w-full border border-slate-300 p-2" value={assetId} onChange={(event) => setAssetId(event.target.value)}>
            <option value="">ทั้งคำร้อง</option>
            {request.data.assets.map((asset) => <option key={asset.id} value={asset.id}>{asset.display_name}</option>)}
          </select>
        </Label>
        <Label title="ประเภท">
          <select className="w-full border border-slate-300 p-2" value={category} onChange={(event) => setCategory(event.target.value)}>
            {issueCategories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </Label>
        <Label title="ระดับความรุนแรง">
          <select className="w-full border border-slate-300 p-2" value={severity} onChange={(event) => setSeverity(event.target.value)}>
            <option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>CRITICAL</option>
          </select>
        </Label>
        <Label title="หัวข้อ">
          <input className="w-full border border-slate-300 p-2" value={title} onChange={(event) => setTitle(event.target.value)} />
        </Label>
      </div>
      <Label title="รายละเอียด">
        <textarea className="min-h-28 w-full border border-slate-300 p-3" value={description} onChange={(event) => setDescription(event.target.value)} />
      </Label>
      <div className="grid gap-5 md:grid-cols-2">
        <Label title="ผลที่คาดหวัง">
          <textarea className="min-h-24 w-full border border-slate-300 p-3" value={expected} onChange={(event) => setExpected(event.target.value)} />
        </Label>
        <Label title="ผลที่พบจริง">
          <textarea className="min-h-24 w-full border border-slate-300 p-3" value={actual} onChange={(event) => setActual(event.target.value)} />
        </Label>
      </div>
      <label className="flex items-center gap-3 text-sm">
        <input type="checkbox" checked={blocked} onChange={(event) => setBlocked(event.target.checked)} />
        ปัญหานี้ทำให้งานดำเนินต่อไม่ได้
      </label>
      <Label title="ไฟล์แนบ">
        <input
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.csv,.txt"
          onChange={(event) => setAttachment(event.target.files?.[0] ?? null)}
        />
      </Label>
      <Button onClick={() => submit.mutate()} disabled={!title || !description || submit.isPending}>
        <Send className="h-4 w-4" /> ส่งรายงานปัญหา
      </Button>
      {submit.isError && <p className="text-sm text-red-700">ไม่สามารถส่งรายงานได้</p>}
    </div>
  );
}

function Label({ title, children }: { title: string; children: ReactNode }) {
  return <label className="block text-sm font-semibold text-slate-700">{title}<div className="mt-2">{children}</div></label>;
}

async function fileAsBase64(file: File): Promise<string> {
  if (file.size > 5_242_880) throw new Error("Attachment exceeds 5 MB");
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 32_768) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 32_768));
  }
  return btoa(binary);
}
