import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  BookOpenCheck,
  Boxes,
  CheckSquare2,
  ClipboardList,
  Database,
  FileWarning,
  Gauge,
  GitBranch,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  UserRound,
  Wrench,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { RoleSwitcher, useCurrentUser } from "@/features/auth/role-switcher";
import { OpenMetadataStatus } from "@/features/health/openmetadata-status";
import { apiRequest } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { Role } from "@/types/api";

interface NavigationItem {
  label: string;
  path: string;
  icon: typeof Gauge;
  roles?: Role[];
}

const navigation: NavigationItem[] = [
  { label: "การแจ้งเตือน", path: "/notifications", icon: Bell },
  { label: "ภาพรวม", path: "/dashboard", icon: Gauge },
  { label: "ค้นหาข้อมูล", path: "/catalog", icon: Search },
  { label: "คำร้องของฉัน", path: "/requests", icon: ClipboardList },
  {
    label: "งานอนุมัติ",
    path: "/approvals",
    icon: CheckSquare2,
    roles: ["DATA_OWNER", "DATA_STEWARD", "SECURITY_REVIEWER", "ADMIN"],
  },
  {
    label: "จัดเตรียมข้อมูล",
    path: "/provisioning",
    icon: Database,
    roles: ["IT_PROVISIONER", "ADMIN"],
  },
  {
    label: "ปัญหาข้อมูล",
    path: "/issues",
    icon: FileWarning,
    roles: ["REQUESTER", "DATA_OWNER", "DATA_STEWARD", "ADMIN"],
  },
  {
    label: "การกำกับดูแล",
    path: "/governance",
    icon: ShieldCheck,
    roles: ["DATA_STEWARD", "ADMIN", "AUDITOR"],
  },
  { label: "การตั้งค่า", path: "/admin/settings", icon: Settings, roles: ["ADMIN"] },
  { label: "นโยบายอนุมัติ", path: "/admin/policies", icon: GitBranch, roles: ["ADMIN"] },
];

function Sidebar({ close }: { close?: () => void }) {
  const user = useCurrentUser();
  const items = navigation.filter(
    (item) => !item.roles || (user.data && item.roles.includes(user.data.role)),
  );
  return (
    <div className="flex h-full flex-col bg-[#10233f] text-white">
      <div className="flex h-20 items-center gap-3 border-b border-white/10 px-5">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-md bg-blue-600">
          <Boxes className="h-6 w-6" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <div className="text-lg font-bold">SiDataReq</div>
          <div className="truncate text-xs text-slate-300">Data Request Portal</div>
        </div>
        {close && (
          <Button className="ml-auto text-white hover:bg-white/10" variant="ghost" size="icon" onClick={close} aria-label="ปิดเมนู">
            <X className="h-5 w-5" aria-hidden="true" />
          </Button>
        )}
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5" aria-label="เมนูหลัก">
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.path}
              to={item.path}
              onClick={close}
              className={({ isActive }) =>
                cn(
                  "flex h-11 items-center gap-3 rounded-md px-3 text-sm font-medium text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white",
                  isActive && "bg-blue-600 text-white",
                )
              }
            >
              <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
              {item.label}
            </NavLink>
          );
        })}
      </nav>
      <div className="border-t border-white/10 p-4">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-slate-700">
            <UserRound className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold">{user.data?.display_name ?? "กำลังโหลด"}</div>
            <div className="truncate text-xs text-slate-400">{user.data?.department ?? ""}</div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const logout = useMutation({
    mutationFn: () => apiRequest<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ["auth"] });
      void navigate("/login", { replace: true });
    },
  });

  return (
    <div className="min-h-screen bg-slate-50 text-slate-950">
      <a href="#main-content" className="sr-only z-50 bg-white px-4 py-3 font-semibold text-blue-700 focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        ข้ามไปยังเนื้อหาหลัก
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block"><Sidebar /></aside>
      {mobileOpen && (
        <div id="mobile-navigation" className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="เมนูนำทาง">
          <button className="absolute inset-0 bg-slate-950/50" onClick={() => setMobileOpen(false)} aria-label="ปิดเมนู" />
          <aside className="relative h-full w-72 max-w-[85vw]"><Sidebar close={() => setMobileOpen(false)} /></aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex min-h-16 items-center gap-3 border-b border-slate-200 bg-white px-4 shadow-sm md:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="เปิดเมนู" aria-expanded={mobileOpen} aria-controls="mobile-navigation">
            <Menu className="h-5 w-5" aria-hidden="true" />
          </Button>
          <div className="hidden sm:block"><OpenMetadataStatus /></div>
          <div className="ml-auto flex min-w-0 items-center gap-1 sm:gap-2">
            <Button asChild variant="ghost" size="icon"><Link to="/notifications" aria-label="การแจ้งเตือน"><Bell className="h-5 w-5" aria-hidden="true" /></Link></Button>
            <RoleSwitcher />
            <Button variant="ghost" size="icon" onClick={() => logout.mutate()} disabled={logout.isPending} aria-label="ออกจากระบบ" title="ออกจากระบบ">
              <LogOut className="h-5 w-5" aria-hidden="true" />
            </Button>
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-[1440px] px-4 py-6 outline-none md:px-8 md:py-8"><Outlet /></main>
      </div>
    </div>
  );
}

export const workflowIcons = { Search, BookOpenCheck, ClipboardList, CheckSquare2, Wrench, Database };
