import { ArrowRight, Plus } from "lucide-react";
import { Link } from "react-router-dom";

import { workflowIcons } from "@/components/layout/app-shell";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/role-switcher";

const workflow = [
  { label: "ค้นหาข้อมูล", detail: "Data Catalog", icon: workflowIcons.Search, path: "/catalog" },
  { label: "ตรวจสอบ Metadata", detail: "คุณภาพและเจ้าของ", icon: workflowIcons.BookOpenCheck, path: "/catalog" },
  { label: "ส่งคำร้อง", detail: "วัตถุประสงค์ชัดเจน", icon: workflowIcons.ClipboardList, path: "/requests" },
  { label: "พิจารณาอนุมัติ", detail: "ตามระดับความเสี่ยง", icon: workflowIcons.CheckSquare2, path: "/approvals" },
  { label: "จัดเตรียมข้อมูล", detail: "ตามเงื่อนไขอนุมัติ", icon: workflowIcons.Wrench, path: "/provisioning" },
  { label: "ส่งมอบและติดตาม", detail: "รับข้อมูลและแจ้งปัญหา", icon: workflowIcons.Database, path: "/requests" },
];

export function DashboardPage() {
  const user = useCurrentUser();

  return (
    <div className="space-y-8">
      <section className="flex flex-col gap-4 border-b border-slate-200 pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="mb-1 text-sm font-semibold text-blue-700">ภาพรวมการร้องขอข้อมูล</p>
          <h1 className="text-2xl font-bold text-slate-950 md:text-3xl">
            สวัสดี {user.data?.display_name ?? "ผู้ใช้งาน"}
          </h1>
          <p className="mt-2 text-sm text-slate-600">{user.data?.department}</p>
        </div>
        <Button asChild>
          <Link to="/requests/new"><Plus className="h-4 w-4" /> สร้างคำร้องใหม่</Link>
        </Button>
      </section>

      <section aria-labelledby="workflow-heading">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 id="workflow-heading" className="text-lg font-bold text-slate-950">ขั้นตอนการขอข้อมูล</h2>
            <p className="mt-1 text-sm text-slate-600">ติดตามงานตั้งแต่ค้นหาข้อมูลจนถึงส่งมอบ</p>
          </div>
        </div>
        <div className="overflow-x-auto pb-2">
          <div className="grid min-w-[940px] grid-cols-6 border-y border-slate-200 bg-white">
            {workflow.map((step, index) => {
              const Icon = step.icon;
              return (
                <Link
                  key={step.label}
                  to={step.path}
                  className="group relative min-h-36 border-r border-slate-200 p-5 last:border-r-0 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-600"
                >
                  <div className="mb-4 flex items-center justify-between">
                    <div className="grid h-10 w-10 place-items-center rounded-md bg-blue-100 text-blue-700 group-hover:bg-blue-700 group-hover:text-white">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="text-xs font-bold text-slate-400">{String(index + 1).padStart(2, "0")}</span>
                  </div>
                  <h3 className="text-sm font-bold text-slate-900">{step.label}</h3>
                  <p className="mt-1 text-xs leading-5 text-slate-500">{step.detail}</p>
                </Link>
              );
            })}
          </div>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="border border-slate-200 bg-white shadow-panel">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <h2 className="font-bold">คำร้องที่ต้องติดตาม</h2>
            <Link className="inline-flex items-center gap-1 text-sm font-semibold text-blue-700 hover:text-blue-900" to="/requests">
              ดูทั้งหมด <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="grid min-h-44 place-items-center px-6 py-10 text-center">
            <div>
              <ClipboardListIcon />
              <p className="mt-4 text-sm font-semibold text-slate-700">ยังไม่มีคำร้องที่ต้องดำเนินการ</p>
            </div>
          </div>
        </div>

        <div className="border border-slate-200 bg-white p-5 shadow-panel">
          <h2 className="font-bold">หลักการใช้ข้อมูล</h2>
          <dl className="mt-4 divide-y divide-slate-100 text-sm">
            <Principle label="Purpose limitation" value="ใช้ตามวัตถุประสงค์ที่อนุมัติ" />
            <Principle label="Least privilege" value="เข้าถึงเท่าที่จำเป็น" />
            <Principle label="Accountability" value="ทุกการดำเนินการตรวจสอบได้" />
          </dl>
        </div>
      </section>
    </div>
  );
}

function Principle({ label, value }: { label: string; value: string }) {
  return (
    <div className="py-3 first:pt-0 last:pb-0">
      <dt className="font-semibold text-slate-900">{label}</dt>
      <dd className="mt-1 text-slate-600">{value}</dd>
    </div>
  );
}

function ClipboardListIcon() {
  const Icon = workflowIcons.ClipboardList;
  return <Icon className="mx-auto h-9 w-9 text-slate-400" />;
}
