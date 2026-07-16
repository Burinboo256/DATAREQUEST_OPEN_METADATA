import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Plus } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { RequestStatusBadge } from "@/features/requests/request-status-badge";
import { apiRequest } from "@/lib/api-client";
import type { RequestListResponse, RequestStatus } from "@/types/api";

const statusFilters: Array<{ value: RequestStatus | ""; label: string }> = [
  { value: "", label: "ทั้งหมด" },
  { value: "DRAFT", label: "ร่าง" },
  { value: "SUBMITTED", label: "ส่งแล้ว" },
  { value: "UNDER_REVIEW", label: "กำลังพิจารณา" },
  { value: "APPROVED", label: "อนุมัติ" },
  { value: "CANCELLED", label: "ยกเลิก" },
];

export function RequestListPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const status = searchParams.get("status") ?? "";
  const requests = useQuery({
    queryKey: ["requests", "list", status],
    queryFn: () =>
      apiRequest<RequestListResponse>(`/requests${status ? `?status=${status}` : ""}`),
  });

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-blue-700">Data Requests</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-950">คำร้องของฉัน</h1>
          <p className="mt-2 text-sm text-slate-600">ติดตามร่างและคำร้องที่ส่งเข้าสู่ระบบแล้ว</p>
        </div>
        <Button asChild><Link to="/requests/new"><Plus className="h-4 w-4" /> สร้างคำร้อง</Link></Button>
      </header>

      <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
        {statusFilters.map((filter) => (
          <button
            key={filter.value}
            className={`h-10 shrink-0 border-b-2 px-3 text-sm font-semibold ${status === filter.value ? "border-blue-700 text-blue-700" : "border-transparent text-slate-600"}`}
            onClick={() => setSearchParams(filter.value ? { status: filter.value } : {})}
          >
            {filter.label}
          </button>
        ))}
      </div>

      {requests.isError && <p className="border border-red-200 bg-red-50 p-4 text-sm text-red-800">ไม่สามารถโหลดรายการคำร้องได้</p>}
      {requests.data?.items.length === 0 && (
        <div className="border-y border-slate-200 py-14 text-center">
          <p className="text-sm font-semibold text-slate-700">ยังไม่มีคำร้องในสถานะนี้</p>
          <Link className="mt-3 inline-block text-sm font-semibold text-blue-700" to="/catalog">เริ่มค้นหาข้อมูล</Link>
        </div>
      )}
      {requests.data && requests.data.items.length > 0 && (
        <div className="overflow-x-auto border-y border-slate-200 bg-white">
          <table className="w-full min-w-[820px] text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr><th className="px-4 py-3">เลขที่</th><th className="px-4 py-3">ชื่อคำร้อง</th><th className="px-4 py-3">สถานะ</th><th className="px-4 py-3">ข้อมูล</th><th className="px-4 py-3">อัปเดตล่าสุด</th><th className="w-12" /></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {requests.data.items.map((request) => (
                <tr key={request.id} className="hover:bg-slate-50">
                  <td className="px-4 py-4 font-mono text-xs text-slate-600">{request.request_number}</td>
                  <td className="px-4 py-4 font-semibold text-slate-900">{request.title || "คำร้องที่ยังไม่มีชื่อ"}</td>
                  <td className="px-4 py-4"><RequestStatusBadge status={request.status} /></td>
                  <td className="px-4 py-4 text-slate-600">{request.asset_count} รายการ</td>
                  <td className="px-4 py-4 text-slate-600">{new Date(request.updated_at).toLocaleString("th-TH")}</td>
                  <td className="px-3"><Link aria-label={`เปิด ${request.request_number}`} to={`/requests/${request.id}`}><ChevronRight className="h-5 w-5 text-slate-400" /></Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
