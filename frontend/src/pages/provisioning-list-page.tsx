import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Database, UserRound } from "lucide-react";
import { Link } from "react-router-dom";

import { RequestStatusBadge } from "@/features/requests/request-status-badge";
import { apiRequest } from "@/lib/api-client";
import type { ProvisioningListResponse } from "@/types/api";

export function ProvisioningListPage() {
  const tasks = useQuery({ queryKey: ["provisioning"], queryFn: () => apiRequest<ProvisioningListResponse>("/provisioning?page_size=50") });
  if (tasks.isPending) return <p className="text-sm text-slate-600">กำลังโหลดคิวจัดเตรียมข้อมูล</p>;
  if (tasks.isError) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่สามารถโหลดคิวจัดเตรียมข้อมูลได้</p>;
  return <div className="space-y-7"><header className="flex items-end justify-between border-b border-slate-200 pb-6"><div><p className="text-sm font-semibold text-blue-700">IT Provisioning Queue</p><h1 className="mt-2 text-3xl font-bold">จัดเตรียมและส่งมอบข้อมูล</h1><p className="mt-2 text-sm text-slate-600">บันทึกการจัดเตรียม ตรวจสอบ และส่งมอบโดยไม่แสดงข้อมูลลับ</p></div><span className="text-sm text-slate-600">{tasks.data.total} งาน</span></header><div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">{tasks.data.items.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-600">ไม่มีงานจัดเตรียมข้อมูล</p> : tasks.data.items.map((task) => <Link key={task.id} to={`/provisioning/${task.id}`} className="grid gap-4 px-5 py-5 hover:bg-slate-50 md:grid-cols-[minmax(0,1fr)_auto_auto] md:items-center"><div><div className="flex flex-wrap items-center gap-3"><span className="font-mono text-xs text-slate-500">{task.request_number}</span><RequestStatusBadge status={task.request_status} /></div><h2 className="mt-2 font-semibold">{task.request_title}</h2><p className="mt-1 text-sm text-slate-600">{task.task_type} · {task.delivery_method ?? "ยังไม่ระบุวิธีส่งมอบ"}</p></div><div className="flex items-center gap-2 text-sm text-slate-600"><UserRound className="h-4 w-4" /> {task.assignee_name ?? "ยังไม่มอบหมาย"}</div><div className="flex items-center gap-2 text-sm font-semibold text-slate-700"><Database className="h-4 w-4 text-blue-700" /> {task.status}<ChevronRight className="h-4 w-4" /></div></Link>)}</div></div>;
}
