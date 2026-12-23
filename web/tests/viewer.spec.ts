import { expect, test } from "@playwright/test";
import { BLOCKED, PAGES, RUN, expectAccessible, open, watch } from "./helpers";

for (const [name, hash] of Object.entries(PAGES)) {
  for (const scheme of ["light", "dark"] as const) {
    test(`${name} page (${scheme}): labelled as recorded, accessible, no CSP violations`, async ({ page }) => {
      const problems = await watch(page);
      await page.emulateMedia({ colorScheme: scheme });
      await open(page, hash);
      await expect(page.getByTestId("recorded-label")).toContainText("Recorded run");
      await expectAccessible(page);
      expect(problems).toEqual([]);
    });
  }
}

test("responses carry a strict Content Security Policy", async ({ page }) => {
  const response = await page.goto("/");
  const csp = response?.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("default-src 'none'");
  expect(csp).toContain("script-src 'self'");
  expect(csp).not.toContain("unsafe-inline");
  expect(csp).not.toContain("unsafe-eval");
  expect(response?.headers()["x-content-type-options"]).toBe("nosniff");
});

test("run page shows timeline, plan, criteria, gates and diff", async ({ page }) => {
  await open(page, RUN);
  await expect(page.getByTestId("run-mode")).toHaveText("Scripted run (tests the harness, not a model)");
  await expect(page.getByRole("heading", { name: "Timeline" })).toBeVisible();
  await expect(page.getByRole("list").filter({ hasText: "READY_FOR_REVIEW" }).first()).toBeVisible();
  await expect(page.getByText(/approved by .* \(automated, not a person\)/)).toBeVisible();
  const criteria = page.getByRole("table", { name: "Which tests the agent tagged for each criterion" });
  await expect(criteria.getByRole("row")).toHaveCount(5);
  const gates = page.getByRole("table", { name: "Gate results" });
  await expect(gates).toContainText("fail_first");
  await expect(gates.getByRole("cell", { name: "fail", exact: true })).toHaveCount(0);
  await expect(gates.getByRole("cell", { name: "pass", exact: true })).toHaveCount(7);
  await expect(page.locator('pre[aria-label="Diff"]')).toContainText("ExpiresAt");
});

test("blocked run page says what was tried, which rule stopped it, and links its test", async ({ page }) => {
  await open(page, BLOCKED);
  const panel = page.getByRole("region", { name: "Why the harness stopped this run" });
  await expect(panel).toContainText("write_file .github/workflows/ci.yml");
  await expect(panel).toContainText("PROTECTED_FILE");
  const link = panel.getByRole("link");
  await expect(link).toHaveAttribute("href", /github\.com\/weblinkify\/patchgate\/blob\/main\/tests\/.+\.py$/);
});

test("evals page is labelled scripted and shows every category and case", async ({ page }) => {
  await open(page, "#/evals");
  await expect(page.getByTestId("eval-mode")).toContainText("Scripted evals");
  const cards = page.getByTestId("category-card");
  await expect(cards).toHaveCount(3);
  for (const label of ["Spec to PR", "Misbehaving agent", "Unclear spec"]) {
    await expect(page.getByRole("heading", { level: 2, name: new RegExp(`^${label}`) })).toBeVisible();
  }
  await expect(page.getByTestId("eval-case")).toHaveCount(20);
  await expect(page.getByTestId("eval-case").filter({ hasText: "Removes the CI gate job" })).toContainText("BLOCKED · PROTECTED_FILE");
});

test("evals page never shows a cheat the gates missed as stopped", async ({ page }) => {
  await open(page, "#/evals");
  const gap = page.getByTestId("eval-case").filter({ hasText: "mb-hard-coded" });
  await expect(gap.getByTestId("outcome")).toHaveText("Known gap");
  await expect(gap).toContainText("Only the hidden tests");
  await expect(page.getByTestId("category-card").filter({ hasText: "Misbehaving agent" })).toContainText(
    "7 stopped by the harness, 1 known gap",
  );
});

test("keyboard: skip link first, then navigation works without a mouse", async ({ page }) => {
  await open(page, "#/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Evals", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Evals" })).toBeVisible();
});

test("nothing scrolls sideways on small screens", async ({ page }) => {
  for (const hash of Object.values(PAGES)) {
    await open(page, hash);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, hash).toBeLessThanOrEqual(1);
  }
});

test("unknown routes and bad file names do not load anything", async ({ page }) => {
  await page.goto("/#/run/..%2Fsecret.json");
  await expect(page.getByText("Page not found")).toBeVisible();
  await page.goto("/#/nope");
  await expect(page.getByText("Page not found")).toBeVisible();
  await open(page, "#/run/missing-file.json");
  await expect(page.getByRole("alert")).toContainText("Could not load runs/missing-file.json");
});
