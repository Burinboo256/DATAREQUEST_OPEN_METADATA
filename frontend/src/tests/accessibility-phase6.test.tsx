import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RouterProvider } from "react-router-dom";
import { expect, test } from "vitest";

import { createTestRouter } from "@/app/router";
import { BasketProvider } from "@/features/catalog/basket-context";

test("provides keyboard landmarks, skip navigation, and an accessible mobile menu", async () => {
  const user = userEvent.setup();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BasketProvider><RouterProvider router={createTestRouter(["/catalog"])} /></BasketProvider>
    </QueryClientProvider>,
  );

  expect(await screen.findByRole("link", { name: "ข้ามไปยังเนื้อหาหลัก" })).toHaveAttribute("href", "#main-content");
  expect(screen.getByRole("navigation", { name: "เมนูหลัก" })).toBeInTheDocument();
  expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");

  const menuButton = screen.getByRole("button", { name: "เปิดเมนู" });
  expect(menuButton).toHaveAttribute("aria-expanded", "false");
  await user.click(menuButton);
  expect(screen.getByRole("dialog", { name: "เมนูนำทาง" })).toBeInTheDocument();
  expect(menuButton).toHaveAttribute("aria-expanded", "true");
});
