import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api-client";
import type { AuthUser } from "@/types/api";

const roleLabels: Record<AuthUser["role"], string> = {
  REQUESTER: "ผู้ขอข้อมูล",
  DATA_OWNER: "เจ้าของข้อมูล",
  DATA_STEWARD: "Data Steward",
  IT_PROVISIONER: "ผู้จัดเตรียมข้อมูล",
  SECURITY_REVIEWER: "ผู้ตรวจสอบความปลอดภัย",
  ADMIN: "ผู้ดูแลระบบ",
  AUDITOR: "ผู้ตรวจสอบ",
};

export function useCurrentUser() {
  return useQuery({
    queryKey: ["auth", "me"],
    queryFn: () => apiRequest<AuthUser>("/auth/me"),
  });
}

export function RoleSwitcher() {
  const queryClient = useQueryClient();
  const currentUser = useCurrentUser();
  const users = useQuery({
    queryKey: ["auth", "mock-users"],
    queryFn: () => apiRequest<AuthUser[]>("/auth/mock-users"),
    retry: false,
    enabled: currentUser.data?.auth_mode === "mock",
  });
  const login = useMutation({
    mutationFn: (userId: string) =>
      apiRequest<AuthUser>("/auth/mock-login", {
        method: "POST",
        body: JSON.stringify({ user_id: userId }),
      }),
    onSuccess: (user) => {
      queryClient.setQueryData(["auth", "me"], user);
    },
  });
  const activateRole = useMutation({
    mutationFn: (role: AuthUser["role"]) =>
      apiRequest<AuthUser>("/auth/roles/activate", {
        method: "POST",
        body: JSON.stringify({ role }),
      }),
    onSuccess: (user) => {
      queryClient.setQueryData(["auth", "me"], user);
    },
  });

  if (!currentUser.data) {
    return null;
  }

  if (currentUser.data.auth_mode !== "mock") {
    if (currentUser.data.roles.length < 2) {
      return (
        <span className="hidden text-sm font-medium text-slate-700 md:inline">
          {roleLabels[currentUser.data.role]}
        </span>
      );
    }
    return (
      <div className="flex min-w-0 items-center gap-2">
        <label className="sr-only" htmlFor="active-role">
          เลือกบทบาทที่ใช้งาน
        </label>
        <select
          id="active-role"
          className="h-10 w-28 rounded-md border border-slate-300 bg-white px-2 text-sm font-medium text-slate-800 outline-none focus:ring-2 focus:ring-blue-600 sm:w-auto sm:max-w-52 sm:px-3"
          value={currentUser.data.role}
          onChange={(event) => activateRole.mutate(event.target.value as AuthUser["role"])}
          disabled={activateRole.isPending}
        >
          {currentUser.data.roles.map((role) => (
            <option key={role} value={role}>
              {roleLabels[role]}
            </option>
          ))}
        </select>
      </div>
    );
  }

  if (!users.data) {
    return null;
  }

  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className="hidden rounded-sm bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-900 lg:inline">
        MOCK AUTH
      </span>
      <label className="sr-only" htmlFor="mock-user">
        เปลี่ยนบทบาทผู้ใช้งานจำลอง
      </label>
      <select
        id="mock-user"
        className="h-10 w-28 rounded-md border border-slate-300 bg-white px-2 text-sm font-medium text-slate-800 outline-none focus:ring-2 focus:ring-blue-600 sm:w-auto sm:max-w-56 sm:px-3"
        value={currentUser.data.id}
        onChange={(event) => login.mutate(event.target.value)}
        disabled={login.isPending}
      >
        {users.data.map((user) => (
          <option key={user.id} value={user.id}>
            {user.display_name} · {roleLabels[user.role]}
          </option>
        ))}
      </select>
    </div>
  );
}
