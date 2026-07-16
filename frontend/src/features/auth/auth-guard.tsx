import { Navigate } from "react-router-dom";
import type { ReactNode } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { useCurrentUser } from "@/features/auth/role-switcher";
import { ApiError } from "@/lib/api-client";

export function AuthGuard() {
  const user = useCurrentUser();

  if (user.isPending) {
    return (
      <div className="grid min-h-screen place-items-center bg-slate-50 text-sm text-slate-600">
        กำลังตรวจสอบสิทธิ์
      </div>
    );
  }
  if (user.error instanceof ApiError && user.error.status === 401) {
    return <Navigate to="/login" replace />;
  }
  if (user.isError) {
    return (
      <div className="grid min-h-screen place-items-center bg-slate-50 px-6 text-center">
        <div>
          <h1 className="text-xl font-bold text-slate-950">ไม่สามารถตรวจสอบสิทธิ์ได้</h1>
          <button
            className="mt-4 text-sm font-semibold text-blue-700 underline"
            onClick={() => void user.refetch()}
          >
            ลองอีกครั้ง
          </button>
        </div>
      </div>
    );
  }
  return <AppShell />;
}

export function PermissionGuard({
  permission,
  children,
}: {
  permission: string;
  children: ReactNode;
}) {
  const user = useCurrentUser();
  if (!user.data?.permissions.includes(permission)) {
    return <Navigate to="/dashboard" replace />;
  }
  return children;
}
