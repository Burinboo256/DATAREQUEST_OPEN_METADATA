import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

import { GovernanceDashboardPage } from "@/pages/governance-dashboard-page";

beforeEach(() => {
  vi.mocked(fetch).mockImplementation(() => Promise.resolve(new Response(JSON.stringify({
    metrics: [
      { key: "open_requests", label: "Open requests", value: 7, definition: "Requests still active." },
      { key: "average_delivery_hours", label: "Average delivery hours", value: 12.5, definition: "Approval to delivery." },
    ],
    requests_by_status: [{ key: "PROVISIONING", count: 3 }],
    issues_by_category: [{ key: "INCORRECT_DATA", count: 2 }],
    requests_by_department: [{ key: "Analytics", count: 5 }],
  }), { status: 200, headers: { "Content-Type": "application/json" } })));
});

test("renders Phase 4 governance metrics and breakdowns", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><GovernanceDashboardPage /></QueryClientProvider>);

  expect(await screen.findByRole("heading", { name: "Governance dashboard" })).toBeInTheDocument();
  expect(screen.getByText("Open requests")).toBeInTheDocument();
  expect(screen.getByText("12.5")).toBeInTheDocument();
  expect(screen.getByText("INCORRECT_DATA")).toBeInTheDocument();
  expect(screen.getByText("Analytics")).toBeInTheDocument();
});
