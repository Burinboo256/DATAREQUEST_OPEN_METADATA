import { expect, type Page, test } from "@playwright/test";

const users = {
  requester: "10000000-0000-0000-0000-000000000001",
  owner: "10000000-0000-0000-0000-000000000002",
  admin: "10000000-0000-0000-0000-000000000006",
};

async function login(page: Page, userId: string) {
  await page.goto("/login");
  const loginResponsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/auth/mock-login") && response.request().method() === "POST",
  );
  await page.locator("#mock-login-user").selectOption(userId);
  const loginResponse = await loginResponsePromise;
  expect(loginResponse.ok(), await loginResponse.text()).toBeTruthy();
  await expect(page).toHaveURL(/\/dashboard$/);
}

async function logout(page: Page) {
  await page.getByRole("button", { name: "ออกจากระบบ" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

test("Phase 9 production-critical browser smoke flow", async ({ page }) => {
  await login(page, users.requester);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await logout(page);

  await login(page, users.requester);
  const catalogResponse = await page.request.get("/api/catalog/search?q=&page=1&page_size=20");
  expect(catalogResponse.ok()).toBeTruthy();
  const catalog = (await catalogResponse.json()) as { items: unknown[] };
  expect(catalog.items.length).toBeGreaterThan(0);
  await page.evaluate((asset) => {
    window.localStorage.setItem("autogov_request_basket", JSON.stringify([asset]));
  }, catalog.items[0]);

  await page.goto("/requests/new");
  await page.getByRole("button", { name: /ถัดไป/ }).click();
  await expect(page.getByRole("heading", { name: "ตรวจสอบ Metadata" })).toBeVisible();
  await page.getByRole("button", { name: /ถัดไป/ }).click();
  await expect(
    page.getByRole("heading", { name: "วัตถุประสงค์และรูปแบบการใช้" }),
  ).toBeVisible();
  await page.getByLabel(/ชื่อคำร้อง/).fill(`Phase 9 browser smoke ${test.info().project.name}`);
  await page.getByLabel(/วัตถุประสงค์ทางธุรกิจ/).fill("ตรวจสอบกระบวนการ production smoke test");
  await page.getByLabel(/มาตรการปกป้องข้อมูล/).fill("ใช้ข้อมูลสังเคราะห์และจำกัดสิทธิ์ตามบทบาท");
  await page.getByLabel(/วันที่เริ่มใช้/).fill("2027-01-01");
  await page.getByLabel(/วันที่สิ้นสุด/).fill("2027-03-31");
  await page.getByRole("button", { name: /ถัดไป/ }).click();
  await expect(page.getByRole("heading", { name: "ตรวจสอบด้านธรรมาภิบาล" })).toBeVisible();
  const declarations = page.locator('main input[type="checkbox"]');
  await expect(declarations).toHaveCount(5);
  for (let index = 0; index < 5; index += 1) {
    await declarations.nth(index).check();
    await expect(declarations.nth(index)).toBeChecked();
  }
  await page.getByRole("button", { name: /ถัดไป/ }).click();
  await expect(page.getByRole("heading", { name: "สรุปคำร้อง" })).toBeVisible();
  await page.getByRole("button", { name: "ส่งคำร้อง" }).click();
  await expect(page).toHaveURL(/\/requests\/[0-9a-f-]+$/);
  const requestId = page.url().split("/").pop();
  expect(requestId).toBeTruthy();

  const detailResponse = await page.request.get(`/api/requests/${requestId}`);
  expect(detailResponse.ok()).toBeTruthy();
  const detail = (await detailResponse.json()) as { approvals: Array<{ id: string }> };
  expect(detail.approvals.length).toBeGreaterThan(0);
  const approvalId = detail.approvals[0].id;

  await logout(page);
  await login(page, users.owner);
  await page.goto(`/approvals/${approvalId}`);
  await page.getByRole("button", { name: "อนุมัติ", exact: true }).click();
  await expect(page).toHaveURL(/\/approvals$/);

  await logout(page);
  await login(page, users.admin);
  await page.goto("/admin/policies");
  await expect(page.getByLabel("Policy version")).toBeVisible();
  await page.getByRole("button", { name: /สร้าง Draft ใหม่/ }).click();
  await expect(page.getByLabel("Policy version").locator("option:checked")).toContainText("DRAFT");
  await logout(page);
});
