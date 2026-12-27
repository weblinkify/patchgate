import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const RUN = "#/run/grant-expiry.json";
export const BLOCKED = "#/run/blocked-edit-workflow.json";
export const MISSED = "#/run/hard-coded.json";
export const QUESTION = "#/run/limit-sharing.json";
export const PAGES = { home: "#/", run: RUN, blocked: BLOCKED, missed: MISSED, question: QUESTION, evals: "#/evals", rules: "#/rules", rule: "#/rules/PROTECTED_FILE" } as const;

/** Collect CSP violations and console errors seen while the page is open. */
export async function watch(page: Page) {
  const problems: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(`console: ${msg.text()}`);
  });
  page.on("pageerror", (err) => problems.push(`page error: ${err.message}`));
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      console.error(`CSP violation: ${e.violatedDirective} ${e.blockedURI}`);
    });
  });
  return problems;
}

export async function open(page: Page, hash: string) {
  await page.goto(`/${hash}`);
  await expect(page.getByRole("main")).not.toContainText("Loading the recording");
}

export async function expectAccessible(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.help} (${String(v.nodes.length)})`)).toEqual([]);
}
