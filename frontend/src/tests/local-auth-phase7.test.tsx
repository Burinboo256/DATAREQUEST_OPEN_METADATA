import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RouterProvider } from "react-router-dom";
import { expect, test, vi } from "vitest";

import { createTestRouter } from "@/app/router";

function renderRoute(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createTestRouter([path])} />
    </QueryClientProvider>,
  );
}

test("shows SiDataReq branding on the login page", async () => {
  renderRoute("/login");

  expect(await screen.findByText("SiDataReq")).toBeInTheDocument();
});

test("submits a local account registration", async () => {
  const user = userEvent.setup();
  const view = renderRoute("/register");
  const inputs = view.container.querySelectorAll("input");

  await user.type(inputs[0], "Local Requester");
  await user.type(inputs[1], "Data Office");
  await user.type(inputs[2], "requester@example.org");
  await user.type(inputs[3], "a-secure-password");
  await user.click(view.container.querySelector("button")!);

  expect(await screen.findByRole("status")).toBeInTheDocument();
  expect(vi.mocked(fetch)).toHaveBeenCalledWith(
    "/api/auth/register",
    expect.objectContaining({ method: "POST", credentials: "include" }),
  );
});

test("confirms an email only after an explicit user action", async () => {
  const user = userEvent.setup();
  const view = renderRoute("/confirm-email?token=one-time-token");

  expect(vi.mocked(fetch)).not.toHaveBeenCalledWith(
    "/api/auth/email/confirm",
    expect.anything(),
  );
  await user.click(view.container.querySelector("button")!);

  expect(await screen.findByRole("status")).toBeInTheDocument();
  expect(vi.mocked(fetch)).toHaveBeenCalledWith(
    "/api/auth/email/confirm",
    expect.objectContaining({ method: "POST", credentials: "include" }),
  );
});
