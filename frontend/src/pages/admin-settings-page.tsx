import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  KeyRound,
  Mail,
  Save,
  Search,
  Settings,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/role-switcher";
import { ApiError, apiRequest } from "@/lib/api-client";
import type {
  AdminConfigResponse,
  AdminUser,
  AdminUserListResponse,
  Role,
} from "@/types/api";

const allRoles: Role[] = [
  "REQUESTER",
  "DATA_OWNER",
  "DATA_STEWARD",
  "IT_PROVISIONER",
  "SECURITY_REVIEWER",
  "ADMIN",
  "AUDITOR",
];

const roleLabels: Record<Role, string> = {
  REQUESTER: "ผู้ขอข้อมูล",
  DATA_OWNER: "เจ้าของข้อมูล",
  DATA_STEWARD: "Data Steward",
  IT_PROVISIONER: "ผู้จัดเตรียมข้อมูล",
  SECURITY_REVIEWER: "ผู้ตรวจสอบความปลอดภัย",
  ADMIN: "ผู้ดูแลระบบ",
  AUDITOR: "ผู้ตรวจสอบ",
};

export function AdminSettingsPage() {
  const [view, setView] = useState<"config" | "users">("config");

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <div className="flex items-center gap-2 text-blue-700">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            <span className="text-sm font-semibold">Administration</span>
          </div>
          <h1 className="mt-2 text-3xl font-bold text-slate-950">ผู้ดูแลระบบ</h1>
        </div>
        <div className="inline-flex border border-slate-300 bg-white p-1" role="tablist" aria-label="มุมมองผู้ดูแลระบบ">
          <TabButton active={view === "config"} onClick={() => setView("config")} icon={<Settings className="h-4 w-4" />}>
            การตั้งค่า
          </TabButton>
          <TabButton active={view === "users"} onClick={() => setView("users")} icon={<Users className="h-4 w-4" />}>
            ผู้ใช้และบทบาท
          </TabButton>
        </div>
      </header>
      {view === "config" ? <ConfigurationView /> : <UserRoleView />}
    </div>
  );
}

function ConfigurationView() {
  const config = useQuery({
    queryKey: ["admin", "config"],
    queryFn: () => apiRequest<AdminConfigResponse>("/admin/config"),
  });
  if (config.isPending) return <Loading />;
  if (config.isError) return <LoadError />;
  const data = config.data;
  return (
    <div className="grid gap-8 xl:grid-cols-2">
      <ConfigSection icon={<KeyRound className="h-5 w-5" />} title="การยืนยันตัวตน">
        <ConfigRow label="Local email/password" value={<Status value={data.authentication.local_enabled} />} />
        <ConfigRow label="OpenID Connect" value={<Status value={data.authentication.oidc_enabled} />} />
        <ConfigRow label="Mock development" value={<Status value={data.authentication.mock_enabled} />} />
        <ConfigRow label="โดเมนอีเมล" value={data.authentication.allowed_email_domains.join(", ") || "-"} />
        <ConfigRow label="อายุ session" value={`${data.authentication.session_hours} ชั่วโมง`} />
        <ConfigRow label="ยืนยันอีเมล" value={`${data.authentication.verification_hours} ชั่วโมง`} />
        <ConfigRow label="Reset password" value={`${data.authentication.password_reset_minutes} นาที`} />
        <ConfigRow label="Secure cookie" value={<Status value={data.authentication.secure_cookie} />} />
      </ConfigSection>

      <ConfigSection icon={<Mail className="h-5 w-5" />} title="อีเมล SMTP">
        <ConfigRow label="สถานะ" value={<Status value={data.email.configured} />} />
        <ConfigRow label="SMTP host" value={data.email.host ?? "-"} />
        <ConfigRow label="Port / transport" value={`${data.email.port} / ${data.email.transport.toUpperCase()}`} />
        <ConfigRow label="Username" value={<Configured value={data.email.username_configured} />} />
        <ConfigRow label="Password" value={<Configured value={data.email.password_configured} />} />
        <ConfigRow label="Sender domain" value={data.email.sender_domain ?? "-"} />
      </ConfigSection>

      <ConfigSection icon={<Database className="h-5 w-5" />} title="Integrations">
        <ConfigRow label="OpenMetadata" value={<Status value={data.integrations.openmetadata_configured} />} />
        <ConfigRow label="OpenMetadata mode" value={data.integrations.openmetadata_mode} />
        <ConfigRow label="OpenMetadata SSL" value={<Status value={data.integrations.openmetadata_ssl_verified} />} />
        <ConfigRow label="OpenMetadata token" value={<Configured value={data.integrations.openmetadata_token_configured} />} />
        <ConfigRow label="Malware scanner" value={data.integrations.malware_scanner_mode} />
        <ConfigRow label="Scanner endpoint" value={<Configured value={data.integrations.malware_scanner_configured} />} />
      </ConfigSection>

      <ConfigSection icon={<Settings className="h-5 w-5" />} title="Application">
        <ConfigRow label="Environment" value={data.application.environment} />
        <ConfigRow label="API documentation" value={<Status value={data.application.api_docs_enabled} />} />
        <ConfigRow label="Allowed hosts" value={data.application.allowed_hosts.join(", ")} />
        <ConfigRow label="CORS origins" value={data.application.cors_origins.join(", ")} />
        <ConfigRow label="Attachment limit" value={`${(data.application.attachment_max_bytes / 1_048_576).toFixed(0)} MB`} />
        <ConfigRow label="Download URL lifetime" value={`${data.application.attachment_url_ttl_seconds} วินาที`} />
      </ConfigSection>
    </div>
  );
}

function UserRoleView() {
  const queryClient = useQueryClient();
  const currentUser = useCurrentUser();
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const users = useQuery({
    queryKey: ["admin", "users", search],
    queryFn: () => apiRequest<AdminUserListResponse>(`/admin/users?search=${encodeURIComponent(search)}&page_size=100`),
  });
  const selected = useMemo(
    () => users.data?.items.find((user) => user.id === selectedId) ?? null,
    [selectedId, users.data],
  );

  useEffect(() => {
    if (!selectedId && users.data?.items[0]) setSelectedId(users.data.items[0].id);
  }, [selectedId, users.data]);
  useEffect(() => {
    if (selected) setRoles(selected.roles.map((assignment) => assignment.role));
  }, [selected]);

  const updateRoles = useMutation({
    mutationFn: () => apiRequest<AdminUser>(`/admin/users/${selectedId}/roles`, {
      method: "PUT",
      body: JSON.stringify({ roles }),
    }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    },
  });

  function toggleRole(role: Role) {
    setRoles((current) => current.includes(role) ? current.filter((item) => item !== role) : [...current, role]);
  }

  return (
    <div className="grid gap-8 xl:grid-cols-[minmax(420px,1.2fr)_minmax(340px,0.8fr)]">
      <section aria-labelledby="user-list-title">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
          <h2 id="user-list-title" className="text-lg font-bold">ผู้ใช้งานทั้งหมด</h2>
          <span className="text-sm text-slate-500">{users.data?.total ?? 0} บัญชี</span>
        </div>
        <label className="relative mt-4 block">
          <span className="sr-only">ค้นหาผู้ใช้งาน</span>
          <Search className="pointer-events-none absolute left-3 top-3 h-5 w-5 text-slate-400" aria-hidden="true" />
          <input
            className="h-11 w-full border border-slate-300 bg-white pl-10 pr-3 text-sm outline-none focus:ring-2 focus:ring-blue-600"
            placeholder="ค้นหาชื่อ อีเมล หรือหน่วยงาน"
            value={search}
            onChange={(event) => { setSearch(event.target.value); setSelectedId(null); }}
          />
        </label>
        {users.isPending && <Loading />}
        {users.isError && <LoadError />}
        <div className="mt-4 divide-y divide-slate-200 border-y border-slate-200 bg-white">
          {users.data?.items.map((user) => (
            <button
              key={user.id}
              className={`grid w-full grid-cols-[1fr_auto] gap-4 px-4 py-4 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-600 ${selectedId === user.id ? "bg-blue-50" : ""}`}
              onClick={() => setSelectedId(user.id)}
            >
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold text-slate-950">{user.display_name}</span>
                <span className="mt-1 block truncate text-xs text-slate-600">{user.email} · {user.department}</span>
              </span>
              <span className="text-right text-xs text-slate-500">
                <span className="block uppercase">{user.auth_mode}</span>
                <span className="mt-1 block">{user.roles.length} role</span>
              </span>
            </button>
          ))}
          {users.data?.items.length === 0 && <p className="px-4 py-8 text-center text-sm text-slate-500">ไม่พบผู้ใช้งาน</p>}
        </div>
      </section>

      <section aria-labelledby="role-editor-title">
        <div className="border-b border-slate-200 pb-3">
          <h2 id="role-editor-title" className="text-lg font-bold">มอบหมายบทบาท</h2>
        </div>
        {!selected ? <p className="mt-6 text-sm text-slate-500">เลือกผู้ใช้งานเพื่อจัดการบทบาท</p> : (
          <form className="mt-5" onSubmit={(event: FormEvent) => { event.preventDefault(); updateRoles.mutate(); }}>
            <div className="border-l-4 border-blue-700 bg-blue-50 px-4 py-3">
              <p className="font-semibold text-slate-950">{selected.display_name}</p>
              <p className="mt-1 break-all text-xs text-slate-600">{selected.email}</p>
              <p className="mt-2 text-xs text-slate-600">
                {selected.active ? "บัญชีเปิดใช้งาน" : "บัญชียังไม่เปิดใช้งาน"} · {selected.email_verified ? "ยืนยันอีเมลแล้ว" : "รอยืนยันอีเมล"}
              </p>
            </div>
            <fieldset className="mt-5 divide-y divide-slate-200 border-y border-slate-200">
              <legend className="sr-only">บทบาทของผู้ใช้งาน</legend>
              {allRoles.map((role) => {
                const isSelfAdmin = selected.id === currentUser.data?.id && role === "ADMIN";
                return (
                  <label key={role} className="flex min-h-14 items-center gap-3 py-3 text-sm">
                    <input
                      type="checkbox"
                      className="h-4 w-4 rounded border-slate-300 text-blue-700 focus:ring-blue-600"
                      checked={roles.includes(role)}
                      disabled={isSelfAdmin}
                      onChange={() => toggleRole(role)}
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block font-semibold text-slate-900">{roleLabels[role]}</span>
                      <span className="block text-xs text-slate-500">{role}</span>
                    </span>
                    {selected.roles.find((item) => item.role === role) && (
                      <span className="text-xs text-slate-500">{selected.roles.find((item) => item.role === role)?.source}</span>
                    )}
                  </label>
                );
              })}
            </fieldset>
            {roles.length === 0 && <p className="mt-3 text-sm text-amber-800" role="alert">ต้องมีอย่างน้อยหนึ่งบทบาท</p>}
            {updateRoles.error && (
              <p className="mt-3 border-l-4 border-red-600 bg-red-50 p-3 text-sm text-red-800" role="alert">
                {updateRoles.error instanceof ApiError ? updateRoles.error.detail : "บันทึกบทบาทไม่สำเร็จ"}
              </p>
            )}
            {updateRoles.isSuccess && <p className="mt-3 text-sm font-semibold text-emerald-700" role="status">บันทึกบทบาทแล้ว</p>}
            <Button className="mt-5 w-full" disabled={roles.length === 0 || updateRoles.isPending}>
              <Save className="h-4 w-4" aria-hidden="true" />
              บันทึกบทบาท
            </Button>
          </form>
        )}
      </section>
    </div>
  );
}

function TabButton({ active, onClick, icon, children }: { active: boolean; onClick: () => void; icon: ReactNode; children: ReactNode }) {
  return <button role="tab" aria-selected={active} className={`flex h-9 items-center gap-2 px-3 text-sm font-semibold ${active ? "bg-blue-700 text-white" : "text-slate-600 hover:bg-slate-100"}`} onClick={onClick}>{icon}{children}</button>;
}

function ConfigSection({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return <section><div className="flex items-center gap-2 border-b border-slate-300 pb-3 text-blue-700">{icon}<h2 className="text-lg font-bold text-slate-950">{title}</h2></div><dl className="divide-y divide-slate-200">{children}</dl></section>;
}

function ConfigRow({ label, value }: { label: string; value: ReactNode }) {
  return <div className="grid grid-cols-[minmax(0,1fr)_minmax(120px,1fr)] gap-4 py-3 text-sm"><dt className="text-slate-600">{label}</dt><dd className="break-words text-right font-medium text-slate-900">{value}</dd></div>;
}

function Status({ value }: { value: boolean }) {
  return <span className={`inline-flex items-center justify-end gap-1.5 ${value ? "text-emerald-700" : "text-slate-500"}`}>{value ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}{value ? "เปิด" : "ปิด"}</span>;
}

function Configured({ value }: { value: boolean }) {
  return <span className={value ? "text-emerald-700" : "text-amber-700"}>{value ? "ตั้งค่าแล้ว" : "ยังไม่ตั้งค่า"}</span>;
}

function Loading() { return <p className="mt-6 text-sm text-slate-500">กำลังโหลดข้อมูล</p>; }
function LoadError() { return <p className="mt-6 border-l-4 border-red-600 bg-red-50 p-4 text-sm text-red-800">ไม่สามารถโหลดข้อมูลผู้ดูแลระบบได้</p>; }
