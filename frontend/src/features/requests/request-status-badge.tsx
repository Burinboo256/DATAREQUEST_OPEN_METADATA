import { Badge } from "@/components/ui/badge";
import type { RequestStatus } from "@/types/api";

const labels: Record<RequestStatus, string> = {
  DRAFT: "ร่าง",
  SUBMITTED: "ส่งแล้ว",
  UNDER_REVIEW: "กำลังพิจารณา",
  NEED_MORE_INFORMATION: "รอข้อมูลเพิ่มเติม",
  RESUBMITTED: "ส่งใหม่แล้ว",
  APPROVED: "อนุมัติ",
  REJECTED: "ไม่อนุมัติ",
  PROVISIONING: "กำลังจัดเตรียม",
  PROVISIONING_BLOCKED: "การจัดเตรียมติดขัด",
  READY_FOR_DELIVERY: "พร้อมส่งมอบ",
  DELIVERED: "ส่งมอบแล้ว",
  IN_USE: "กำลังใช้งาน",
  ISSUE_REPORTED: "แจ้งปัญหา",
  INVESTIGATING: "กำลังตรวจสอบ",
  RESOLVED: "แก้ไขแล้ว",
  CLOSED: "ปิดแล้ว",
  CANCELLED: "ยกเลิก",
  EXPIRED: "หมดอายุ",
};

export function RequestStatusBadge({ status }: { status: RequestStatus }) {
  const style =
    status === "DRAFT"
      ? "border-slate-300 bg-slate-50 text-slate-700"
      : status === "CANCELLED" || status === "REJECTED"
        ? "border-red-300 bg-red-50 text-red-800"
        : status === "APPROVED" || status === "DELIVERED"
          ? "border-emerald-300 bg-emerald-50 text-emerald-800"
          : "border-blue-300 bg-blue-50 text-blue-800";
  return <Badge className={style}>{labels[status]}</Badge>;
}
