import { useQuery } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, CloudOff } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { apiRequest } from "@/lib/api-client";
import type { OpenMetadataHealth } from "@/types/api";

export function useOpenMetadataHealth() {
  return useQuery({
    queryKey: ["health", "openmetadata"],
    queryFn: () => apiRequest<OpenMetadataHealth>("/health/openmetadata"),
    refetchInterval: 60_000,
  });
}

export function OpenMetadataStatus() {
  const health = useOpenMetadataHealth();

  if (health.isPending) {
    return <div className="h-7 w-36 animate-pulse rounded bg-slate-200" aria-label="กำลังตรวจสอบระบบ Metadata" />;
  }

  if (!health.data || health.isError) {
    return (
      <Badge className="border-rose-200 bg-rose-50 text-rose-800">
        <CloudOff className="h-3.5 w-3.5" /> Metadata ไม่พร้อม
      </Badge>
    );
  }

  const connected = health.data.status === "ok";
  const mock = health.data.status === "mock";
  const Icon = connected ? CircleCheck : CircleAlert;
  return (
    <Badge
      className={
        connected
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : mock
            ? "border-amber-200 bg-amber-50 text-amber-900"
            : "border-slate-200 bg-slate-100 text-slate-700"
      }
      title={health.data.message}
    >
      <Icon className="h-3.5 w-3.5" />
      {connected
        ? `OpenMetadata ${health.data.version ?? "พร้อมใช้งาน"}`
        : mock
          ? "OpenMetadata จำลอง"
          : "OpenMetadata ยังไม่เชื่อมต่อ"}
    </Badge>
  );
}
