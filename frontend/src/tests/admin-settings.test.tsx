import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { AdminSettingsPage } from "@/pages/admin-settings-page";

const adminUser = {
  id: "10000000-0000-0000-0000-000000000006",
  email: "admin@autogov.local",
  display_name: "Admin User",
  department: "IT",
  active: true,
  email_verified: true,
  auth_mode: "mock",
  role: "ADMIN",
  roles: ["ADMIN"],
  role_scopes: [{ role: "ADMIN", scope_type: "GLOBAL", scope_value: "" }],
  permissions: ["admin:manage"],
};

const managedUser = {
  id: "20000000-0000-0000-0000-000000000001",
  email: "user@mahidol.ac.th",
  display_name: "Managed User",
  department: "Data Office",
  active: true,
  email_verified: true,
  auth_mode: "local",
  roles: [{ role: "REQUESTER", source: "LOCAL" }],
  created_at: "2026-07-14T00:00:00Z",
  updated_at: "2026-07-14T00:00:00Z",
};

beforeEach(() => {
  vi.mocked(fetch).mockImplementation((input) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const data = url.includes("/auth/me")
      ? adminUser
      : url.includes("/admin/config")
        ? {
            authentication: { mock_enabled: true, local_enabled: true, oidc_enabled: false, allowed_email_domains: ["mahidol.ac.th"], session_hours: 8, verification_hours: 24, password_reset_minutes: 30, secure_cookie: false },
            email: { configured: true, host: "smtp.gmail.com", port: 587, transport: "starttls", username_configured: true, password_configured: true, sender_domain: "mahidol.ac.th" },
            integrations: { openmetadata_configured: true, openmetadata_mode: "external", openmetadata_ssl_verified: true, openmetadata_token_configured: true, malware_scanner_mode: "placeholder", malware_scanner_configured: false },
            application: { environment: "development", api_docs_enabled: true, allowed_hosts: ["localhost"], cors_origins: ["http://localhost:8080"], attachment_max_bytes: 5242880, attachment_url_ttl_seconds: 300 },
          }
        : url.includes("/admin/users/")
          ? { ...managedUser, roles: [{ role: "REQUESTER", source: "ADMIN" }, { role: "DATA_STEWARD", source: "ADMIN" }] }
          : { items: [managedUser], total: 1, page: 1, page_size: 100 };
    return Promise.resolve(new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } }));
  });
});

test("shows safe configuration and assigns a role", async () => {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AdminSettingsPage /></QueryClientProvider>);

  expect(await screen.findByText("smtp.gmail.com")).toBeInTheDocument();
  expect(screen.getAllByText("mahidol.ac.th")).toHaveLength(2);

  await user.click(screen.getByRole("tab", { name: /ผู้ใช้และบทบาท/ }));
  await waitFor(() => expect(screen.getAllByText("Managed User")).toHaveLength(2));
  await user.click(await screen.findByRole("checkbox", { name: /DATA_STEWARD/ }));
  await user.click(screen.getByRole("button", { name: /บันทึกบทบาท/ }));

  expect(await screen.findByRole("status")).toBeInTheDocument();
  expect(vi.mocked(fetch)).toHaveBeenCalledWith(
    "/api/admin/users/20000000-0000-0000-0000-000000000001/roles",
    expect.objectContaining({ method: "PUT" }),
  );
});
