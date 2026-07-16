import { Inbox } from "lucide-react";
import { useLocation } from "react-router-dom";

const titles: Record<string, string> = {
  "/catalog": "ค้นหาข้อมูล",
  "/requests": "คำร้องของฉัน",
  "/requests/new": "สร้างคำร้องใหม่",
  "/approvals": "งานอนุมัติ",
  "/provisioning": "จัดเตรียมข้อมูล",
  "/issues": "ปัญหาข้อมูล",
  "/governance": "การกำกับดูแล",
  "/admin/settings": "การตั้งค่า",
  "/notifications": "การแจ้งเตือน",
  "/profile": "ข้อมูลส่วนตัว",
};

export function EmptySectionPage() {
  const location = useLocation();
  const title = titles[location.pathname] ?? "SiDataReq";

  return (
    <section>
      <div className="border-b border-slate-200 pb-5">
        <h1 className="text-2xl font-bold text-slate-950">{title}</h1>
      </div>
      <div className="mt-6 grid min-h-80 place-items-center border border-dashed border-slate-300 bg-white p-8 text-center">
        <div>
          <Inbox className="mx-auto h-10 w-10 text-slate-400" />
          <p className="mt-4 font-semibold text-slate-700">ยังไม่มีรายการ</p>
        </div>
      </div>
    </section>
  );
}
