import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogIn, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/role-switcher";
import { ApiError, apiRequest } from "@/lib/api-client";
import type { AuthConfig, AuthUser } from "@/types/api";

export function LoginPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const currentUser = useCurrentUser();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const config = useQuery({
    queryKey: ["auth", "config"],
    queryFn: () => apiRequest<AuthConfig>("/auth/config"),
  });
  const users = useQuery({
    queryKey: ["auth", "mock-users"],
    queryFn: () => apiRequest<AuthUser[]>("/auth/mock-users"),
    enabled: config.data?.mock_enabled === true,
    retry: false,
  });
  const mockLogin = useMutation({
    mutationFn: (userId: string) =>
      apiRequest<AuthUser>("/auth/mock-login", {
        method: "POST",
        body: JSON.stringify({ user_id: userId }),
      }),
    onSuccess: (user) => {
      queryClient.setQueryData(["auth", "me"], user);
      void navigate("/dashboard", { replace: true });
    },
  });
  const localLogin = useMutation({
    mutationFn: () =>
      apiRequest<AuthUser>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      }),
    onSuccess: (user) => {
      queryClient.setQueryData(["auth", "me"], user);
      void navigate("/dashboard", { replace: true });
    },
  });

  function submitLocalLogin(event: FormEvent) {
    event.preventDefault();
    localLogin.mutate();
  }

  if (currentUser.data) return <Navigate to="/dashboard" replace />;

  return (
    <main className="grid min-h-screen bg-slate-50 lg:grid-cols-[minmax(320px,0.8fr)_1.2fr]">
      <section className="flex flex-col justify-between bg-[#10233f] p-8 text-white md:p-12" aria-labelledby="product-name">
        <div className="flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-md bg-blue-600">
            <ShieldCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <span id="product-name" className="text-xl font-bold">SiDataReq</span>
        </div>
        <div className="my-16 max-w-xl">
          <h1 className="text-4xl font-bold leading-tight md:text-5xl">Data Request Portal</h1>
          <p className="mt-5 max-w-lg text-base leading-7 text-slate-300">
            ระบบกลางสำหรับร้องขอ อนุมัติ และติดตามการเข้าถึงข้อมูลอย่างปลอดภัย
          </p>
        </div>
        <p className="text-xs text-slate-400">SiDATA Data Governance</p>
      </section>

      <section className="flex items-center justify-center px-6 py-12" aria-labelledby="login-heading">
        <div className="w-full max-w-md rounded-md border border-slate-200 bg-white p-7 shadow-sm md:p-9">
          <h2 id="login-heading" className="text-2xl font-bold text-slate-950">เข้าสู่ระบบ</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">ใช้บัญชีองค์กรที่ได้รับสิทธิ์ใน SiDataReq</p>

          <div aria-live="polite">
            {config.isPending && <p className="mt-8 text-sm text-slate-500">กำลังโหลดการตั้งค่า</p>}
            {(config.isError || mockLogin.isError || localLogin.isError) && (
              <p className="mt-8 border-l-4 border-red-600 bg-red-50 p-4 text-sm text-red-800">
                {localLogin.error instanceof ApiError
                  ? localLogin.error.detail
                  : "ไม่สามารถเชื่อมต่อบริการยืนยันตัวตนได้ กรุณาลองอีกครั้ง"}
              </p>
            )}
          </div>

          {config.data?.local_enabled && (
            <form className="mt-8 space-y-4" onSubmit={submitLocalLogin}>
              <label className="block space-y-2 text-sm font-semibold text-slate-800">
                <span>อีเมล</span>
                <input
                  className="h-11 w-full rounded-md border border-slate-300 px-3 text-sm"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </label>
              <label className="block space-y-2 text-sm font-semibold text-slate-800">
                <span>รหัสผ่าน</span>
                <input
                  className="h-11 w-full rounded-md border border-slate-300 px-3 text-sm"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </label>
              <Button className="w-full" disabled={localLogin.isPending}>
                <LogIn className="h-4 w-4" aria-hidden="true" />
                เข้าสู่ระบบ
              </Button>
              <div className="flex flex-wrap justify-between gap-3 text-sm font-semibold text-blue-700">
                <Link to="/register">สมัครบัญชี</Link>
                <Link to="/forgot-password">ลืมรหัสผ่าน</Link>
              </div>
            </form>
          )}

          {config.data?.oidc_enabled && (
            <Button
              className={config.data.local_enabled ? "mt-4 w-full" : "mt-8 w-full"}
              variant={config.data.local_enabled ? "outline" : "default"}
              onClick={() => window.location.assign(config.data.login_path)}
            >
              <LogIn className="h-4 w-4" aria-hidden="true" />
              เข้าสู่ระบบด้วยบัญชีองค์กร
            </Button>
          )}

          {config.data?.mock_enabled && users.data && (
            <div className="mt-8 border-t border-slate-200 pt-6">
              <label className="text-sm font-semibold text-slate-800" htmlFor="mock-login-user">
                ผู้ใช้จำลองสำหรับการพัฒนา
              </label>
              <select
                id="mock-login-user"
                className="mt-2 h-11 w-full rounded-md border border-slate-300 bg-white px-3 text-sm outline-none focus:ring-2 focus:ring-blue-600"
                defaultValue=""
                onChange={(event) => event.target.value && mockLogin.mutate(event.target.value)}
                disabled={mockLogin.isPending}
              >
                <option value="" disabled>เลือกผู้ใช้</option>
                {users.data.map((user) => <option key={user.id} value={user.id}>{user.display_name}</option>)}
              </select>
            </div>
          )}

          {config.data && !config.data.local_enabled && !config.data.oidc_enabled && !config.data.mock_enabled && (
            <p className="mt-8 border-l-4 border-amber-500 bg-amber-50 p-4 text-sm text-amber-900">
              ยังไม่ได้ตั้งค่าผู้ให้บริการยืนยันตัวตน
            </p>
          )}
        </div>
      </section>
    </main>
  );
}
