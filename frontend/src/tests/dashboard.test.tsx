import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { RouterProvider } from "react-router-dom";
import { expect, test } from "vitest";

import { createTestRouter } from "@/app/router";

test("renders the Thai dashboard and core request workflow", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createTestRouter(["/dashboard"])} />
    </QueryClientProvider>,
  );

  expect(await screen.findByRole("heading", { name: /สวัสดี กิตติยา/ })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "ขั้นตอนการขอข้อมูล" })).toBeInTheDocument();
  expect(screen.getAllByText("ค้นหาข้อมูล").length).toBeGreaterThan(0);
  expect(screen.getByText("พิจารณาอนุมัติ")).toBeInTheDocument();
  expect(screen.getByText("จัดเตรียมข้อมูล")).toBeInTheDocument();
});
