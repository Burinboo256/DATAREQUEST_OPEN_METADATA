import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RouterProvider } from "react-router-dom";
import { expect, test } from "vitest";

import { createTestRouter } from "@/app/router";
import { BasketProvider } from "@/features/catalog/basket-context";

test("searches the catalog and adds a verified asset to the request basket", async () => {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BasketProvider><RouterProvider router={createTestRouter(["/catalog"])} /></BasketProvider>
    </QueryClientProvider>,
  );

  expect(await screen.findByRole("heading", { name: "ค้นหาข้อมูล" })).toBeInTheDocument();
  expect(await screen.findByText("Patient Encounter")).toBeInTheDocument();
  await user.click(await screen.findByRole("button", { name: "เพิ่ม" }));
  expect(screen.getByRole("button", { name: "เลือกแล้ว" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /สร้างคำร้อง/ })).toHaveAttribute("href", "/requests/new");
});
