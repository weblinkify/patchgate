import { expect, test } from "@playwright/test";

test("production viewer is up, labelled and protected by its CSP", async ({ page }) => {
  const response = await page.goto("/");
  expect(response?.status()).toBe(200);
  expect(response?.headers()["content-security-policy"]).toContain("default-src 'none'");
  await expect(page.getByTestId("recorded-label")).toContainText("Recorded run");
  await expect(page.getByRole("heading", { level: 1, name: "Recorded runs" })).toBeVisible();
  await page.goto("/#/evals");
  await expect(page.getByTestId("eval-mode")).toContainText("Scripted evals");
});
