import { useQuery } from "@tanstack/react-query";
import { FilePenLine } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { MetadataProposalListResponse } from "@/types/api";

export function MetadataGapsPage() {
  const proposals = useQuery({ queryKey: ["metadata-proposals"], queryFn: () => apiRequest<MetadataProposalListResponse>("/metadata-proposals?page_size=50") });
  if (proposals.isPending) return <p className="text-sm text-slate-600">กำลังโหลด Metadata Proposals</p>;
  if (proposals.isError) return <p className="text-sm text-red-700">ไม่สามารถโหลด Metadata Proposals ได้</p>;
  return <div className="space-y-7"><header className="border-b border-slate-200 pb-6"><div className="flex items-center gap-2 text-blue-700"><FilePenLine className="h-5 w-5" /><span className="text-sm font-semibold">Metadata Change Proposals</span></div><h1 className="mt-2 text-3xl font-bold">ข้อเสนอปรับปรุง Metadata</h1><p className="mt-2 text-sm text-slate-600">รายการนี้เป็นข้อเสนอใน SiDataReq และยังไม่แก้ไข OpenMetadata</p></header><div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">{proposals.data.items.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-600">ยังไม่มีข้อเสนอ</p> : proposals.data.items.map((item) => <div key={item.id} className="px-5 py-5"><div className="flex flex-wrap items-center gap-3"><span className="text-sm font-semibold">{item.change_type}</span><span className="text-xs text-slate-500">{item.status}</span></div><p className="mt-2 break-all text-sm text-slate-700">{item.target_fqn}</p><p className="mt-2 text-sm text-slate-600">{item.justification}</p><p className="mt-2 text-xs text-slate-500">เสนอโดย {item.proposed_by_name}</p></div>)}</div></div>;
}
