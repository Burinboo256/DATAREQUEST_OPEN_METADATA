import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { RouterProvider } from "react-router-dom";
import { expect, test } from "vitest";

import { createTestRouter } from "@/app/router";
import { BasketProvider } from "@/features/catalog/basket-context";

test("shows governed metadata, quality, and lineage on asset detail", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BasketProvider><RouterProvider router={createTestRouter(["/catalog/table/catalog-asset-id"])} /></BasketProvider>
    </QueryClientProvider>,
  );

  expect(await screen.findByRole("heading", { name: "Patient Encounter" })).toBeInTheDocument();
  expect(await screen.findByRole("heading", { name: "คุณภาพข้อมูล" })).toBeInTheDocument();
  expect(await screen.findByText("row_count")).toBeInTheDocument();
  expect(await screen.findByText("Source Events")).toBeInTheDocument();
  expect(screen.queryByText(/select count/i)).not.toBeInTheDocument();
});
