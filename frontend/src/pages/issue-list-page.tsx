import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ChevronRight, UserRound } from "lucide-react";
import { Link } from "react-router-dom";

import { apiRequest } from "@/lib/api-client";
import type { IssueListResponse } from "@/types/api";

export function IssueListPage() {
  const issues = useQuery({ queryKey: ["issues"], queryFn: () => apiRequest<IssueListResponse>("/issues?page_size=50") });
  if (issues.isPending) return <p className="text-sm text-slate-600">กำลังโหลดรายการปัญหา</p>;
  if (issues.isError) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่สามารถโหลดรายการปัญหาได้</p>;
  return <div className="space-y-7"><header className="flex items-end justify-between border-b border-slate-200 pb-6"><div><p className="text-sm font-semibold text-blue-700">Data Issues</p><h1 className="mt-2 text-3xl font-bold">ปัญหาข้อมูลและการเข้าถึง</h1><p className="mt-2 text-sm text-slate-600">ติดตามการตรวจสอบ สาเหตุ และแนวทางแก้ไข</p></div><span className="text-sm text-slate-600">{issues.data.total} รายการ</span></header><div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">{issues.data.items.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-600">ยังไม่มีปัญหาที่รายงาน</p> : issues.data.items.map((issue) => <Link key={issue.id} to={`/steward/issues/${issue.id}`} className="grid gap-4 px-5 py-5 hover:bg-slate-50 md:grid-cols-[minmax(0,1fr)_auto_auto] md:items-center"><div><div className="flex flex-wrap items-center gap-3"><span className="font-mono text-xs text-slate-500">{issue.request_number}</span><span className="text-xs font-semibold text-slate-600">{issue.status}</span>{issue.work_blocked && <span className="bg-red-50 px-2 py-1 text-xs font-semibold text-red-700">งานติดขัด</span>}</div><h2 className="mt-2 font-semibold">{issue.title}</h2><p className="mt-1 text-sm text-slate-600">{issue.category} · {issue.severity} · {issue.asset_name ?? "ทั้งคำร้อง"}</p></div><div className="flex items-center gap-2 text-sm text-slate-600"><UserRound className="h-4 w-4" /> {issue.assigned_steward_name ?? "ยังไม่มอบหมาย"}</div><div className="flex items-center gap-2 text-sm font-semibold"><AlertTriangle className="h-4 w-4 text-amber-600" /> {issue.priority}<ChevronRight className="h-4 w-4" /></div></Link>)}</div></div>;
}
