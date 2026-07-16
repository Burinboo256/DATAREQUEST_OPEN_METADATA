import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check } from "lucide-react";

import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api-client";
import type { NotificationListResponse } from "@/types/api";

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const notifications = useQuery({ queryKey: ["notifications"], queryFn: () => apiRequest<NotificationListResponse>("/notifications?page_size=50") });
  const read = useMutation({ mutationFn: (id: string) => apiRequest(`/notifications/${id}/read`, { method: "POST" }), onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["notifications"] }) });
  if (notifications.isPending) return <p className="text-sm text-slate-600">กำลังโหลดการแจ้งเตือน</p>;
  if (notifications.isError) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่สามารถโหลดการแจ้งเตือนได้</p>;
  return <div className="space-y-7"><header className="flex items-end justify-between border-b border-slate-200 pb-6"><div><div className="flex items-center gap-2 text-blue-700"><Bell className="h-5 w-5" /><span className="text-sm font-semibold">Notifications</span></div><h1 className="mt-2 text-3xl font-bold">การแจ้งเตือน</h1></div><span className="text-sm text-slate-600">ยังไม่อ่าน {notifications.data.unread}</span></header><div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">{notifications.data.items.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-600">ยังไม่มีการแจ้งเตือน</p> : notifications.data.items.map((item) => <div key={item.id} className={`flex items-start justify-between gap-4 px-5 py-5 ${item.read_at ? "" : "bg-blue-50/50"}`}><div><p className="font-semibold text-slate-950">{item.title}</p><p className="mt-1 text-sm leading-6 text-slate-700">{item.message}</p><p className="mt-2 text-xs text-slate-500">{new Date(item.created_at).toLocaleString("th-TH")}</p></div>{!item.read_at && <Button variant="ghost" size="icon" aria-label="อ่านแล้ว" title="อ่านแล้ว" onClick={() => read.mutate(item.id)}><Check className="h-4 w-4" /></Button>}</div>)}</div></div>;
}
