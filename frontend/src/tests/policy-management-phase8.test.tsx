import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { PolicyManagementPage } from "@/pages/policy-management-page";

const summary = {
  id: "30000000-0000-0000-0000-000000000001",
  version: 1,
  status: "PUBLISHED",
  title: "Default governance policy",
  description: "Baseline policy",
  based_on_id: null,
  lock_version: 2,
  risk_rule_count: 1,
  workflow_rule_count: 1,
  created_by_id: null,
  published_by_id: null,
  created_at: "2026-07-14T00:00:00Z",
  updated_at: "2026-07-14T00:00:00Z",
  published_at: "2026-07-14T00:00:00Z",
  retired_at: null,
};

const policy = {
  ...summary,
  risk_rules: [{
    code: "PERSONAL_DATA",
    name: "Personal data requested",
    description: "Personal data increases risk.",
    priority: 10,
    condition: { match: "ALL", predicates: [{ field: "contains_personal_data", operator: "eq", value: true }] },
    score: 30,
    severity: "HIGH",
    enabled: true,
  }],
  workflow_rules: [{
    code: "BASE_OWNER_REVIEW",
    name: "Data owner review",
    description: "Every request requires owner review.",
    priority: 10,
    condition: { match: "ALL", predicates: [{ field: "always", operator: "eq", value: true }] },
    steps: [{ approval_type: "DATA_OWNER", label: "Data Owner", reason: "Business ownership review" }],
    enabled: true,
  }],
};

const draftSummary = {
  ...summary,
  id: "30000000-0000-0000-0000-000000000002",
  version: 2,
  status: "DRAFT",
  title: "Adjusted policy",
  based_on_id: summary.id,
  lock_version: 1,
  published_at: null,
};
const draftPolicy = {
  ...policy,
  ...draftSummary,
  risk_rules: [{ ...policy.risk_rules[0], score: 40 }],
};

beforeEach(() => {
  vi.mocked(fetch).mockImplementation((input) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const data = url.endsWith("/admin/policies")
      ? { items: [draftSummary, summary], active_version_id: summary.id }
      : url.includes("/simulate")
        ? {
            policy_version_id: summary.id,
            policy_version_number: 1,
            request_id: "40000000-0000-0000-0000-000000000001",
            score: 70,
            level: "HIGH",
            reasons: [{ code: "PERSONAL_DATA", name: "Personal data requested", description: "Personal data increases risk.", score: 30, severity: "HIGH" }],
            approval_route: [{ sequence: 1, approval_type: "DATA_OWNER", label: "Data Owner", reason: "Business ownership review" }],
            estimated_review_hours: 72,
          }
        : url.endsWith(draftSummary.id)
          ? draftPolicy
          : policy;
    return Promise.resolve(new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } }));
  });
});

test("shows a rule diff against the base policy version", async () => {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><PolicyManagementPage /></QueryClientProvider>);

  await screen.findByText("Personal data requested");
  await user.selectOptions(screen.getByLabelText("Policy version"), draftSummary.id);
  await user.click(await screen.findByRole("tab", { name: "Changes" }));
  expect(await screen.findByRole("heading", { name: "Changes from version 1" })).toBeInTheDocument();
  expect(screen.getByText("PERSONAL_DATA")).toBeInTheDocument();
  expect(screen.getByText("Changed")).toBeInTheDocument();
});

test("shows versioned risk and approval policies and runs a simulation", async () => {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><PolicyManagementPage /></QueryClientProvider>);

  expect(await screen.findByRole("heading", { name: "กฎความเสี่ยงและเส้นทางอนุมัติ" })).toBeInTheDocument();
  expect(await screen.findByText("Personal data requested")).toBeInTheDocument();

  await user.click(screen.getByRole("tab", { name: /Approval Policy/ }));
  expect(await screen.findByText("Data owner review")).toBeInTheDocument();

  await user.click(screen.getByRole("tab", { name: "Simulation" }));
  await user.type(screen.getByLabelText("Request ID"), "40000000-0000-0000-0000-000000000001");
  await user.click(screen.getByRole("button", { name: "ทดสอบ" }));
  expect(await screen.findByText("70")).toBeInTheDocument();
  expect(screen.getByText("HIGH")).toBeInTheDocument();
  expect(vi.mocked(fetch)).toHaveBeenCalledWith(
    `/api/admin/policies/${summary.id}/simulate`,
    expect.objectContaining({ method: "POST" }),
  );
});
