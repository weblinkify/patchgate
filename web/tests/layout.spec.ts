import { expect, test, type Locator, type Page } from "@playwright/test";
import { PAGES, open } from "./helpers";

const header = (page: Page) => page.getByRole("banner");
const menu = (page: Page) => page.getByRole("navigation", { name: "Main" });

async function box(target: Locator) {
  const found = await target.boundingBox();
  if (!found) throw new Error(`not laid out: ${String(target)}`);
  return { ...found, right: found.x + found.width, bottom: found.y + found.height };
}

async function scrollToBottom(page: Page) {
  await page.evaluate(() => { window.scrollTo(0, document.documentElement.scrollHeight); });
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(200);
}

/** True when the middle of the element is what a visitor sees there, not something drawn over it. */
const onTop = (target: Locator) => target.evaluate((el) => {
  const r = el.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return hit !== null && el.contains(hit);
});

test.describe("1440x900", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("header and menu stay in place at the bottom of the home page", async ({ page }) => {
    await open(page, "#/");
    await expect(page.getByTestId("run-card").first()).toBeVisible();
    await scrollToBottom(page);
    const top = await box(header(page));
    const side = await box(menu(page));
    expect(top.y).toBe(0);
    expect(side.y).toBeCloseTo(top.bottom, 0);
    expect(side.bottom).toBeCloseTo(900, 0);
    expect(await onTop(page.getByTestId("recorded-label"))).toBe(true);
    for (const link of await menu(page).getByRole("link").all()) expect(await onTop(link)).toBe(true);
  });

  test("changing page starts at the top", async ({ page }) => {
    await open(page, "#/");
    await expect(page.getByTestId("run-card").first()).toBeVisible();
    await scrollToBottom(page);
    await menu(page).getByRole("link", { name: "Evals", exact: true }).click();
    const title = page.getByRole("heading", { level: 1, name: "Evals" });
    await expect(title).toBeVisible();
    expect(await page.evaluate(() => window.scrollY)).toBe(0);
    expect((await box(title)).y).toBeGreaterThan((await box(header(page))).bottom);
  });

  test("the skip link is visible when focused after scrolling", async ({ page }) => {
    await open(page, "#/");
    await expect(page.getByTestId("run-card").first()).toBeVisible();
    await scrollToBottom(page);
    const skip = page.getByRole("link", { name: "Skip to content" });
    await skip.focus();
    await expect(skip).toBeInViewport({ ratio: 1 });
    expect(await onTop(skip)).toBe(true);
  });
});

test.describe("a window shorter than the menu", () => {
  test.use({ viewport: { width: 1440, height: 160 } });

  test("the menu scrolls on its own", async ({ page }) => {
    await open(page, "#/");
    const last = menu(page).getByRole("link", { name: "Source" });
    await expect(last).not.toBeInViewport();
    await menu(page).evaluate((el) => { el.scrollTop = el.scrollHeight; });
    await expect(last).toBeInViewport({ ratio: 1 });
    expect(await page.evaluate(() => window.scrollY)).toBe(0);
  });
});

for (const viewport of [{ width: 1440, height: 900 }, { width: 1920, height: 1080 }]) {
  test.describe(`${String(viewport.width)}x${String(viewport.height)}`, () => {
    test.use({ viewport });

    test("content starts 32 px from the menu and lines up with the footer", async ({ page }) => {
      for (const hash of [PAGES.home, PAGES.run, PAGES.evals, PAGES.rules]) {
        await open(page, hash);
        const title = page.getByRole("heading", { level: 1 });
        await expect(title).toBeVisible();
        const start = (await box(title)).x;
        expect(Math.abs(start - (await box(menu(page))).right - 32), hash).toBeLessThanOrEqual(2);
        expect((await box(page.getByRole("contentinfo").locator("p"))).x, hash).toBeCloseTo(start, 0);
      }
    });
  });
}

for (const [width, columns] of [[390, 1], [1440, 2], [1920, 3]] as const) {
  test(`run cards use ${String(columns)} column(s) at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "#/");
    const cards = page.getByRole("region", { name: "The agent broke a rule" }).getByTestId("run-card");
    await expect(cards).toHaveCount(5);
    const lefts = await cards.evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().left)));
    expect(new Set(lefts).size).toBe(columns);
  });
}

test.describe("390x844", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the header scrolls away, the menu stays at the top and nothing scrolls sideways", async ({ page }) => {
    for (const hash of Object.values(PAGES)) {
      await open(page, hash);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await scrollToBottom(page);
      expect((await box(menu(page))).y, hash).toBeCloseTo(0, 0);
      expect(await onTop(menu(page).getByRole("link", { name: "Runs" })), hash).toBe(true);
      await expect(header(page)).not.toBeInViewport();
      await page.evaluate(() => { window.scrollBy(200, 0); });
      expect(await page.evaluate(() => window.scrollX), hash).toBe(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), hash).toBeLessThanOrEqual(0);
    }
  });
});

for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }, { width: 390, height: 480 }]) {
  test(`a rule link shows the whole rule title below the bar at ${String(viewport.width)}x${String(viewport.height)}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    // On phones the header scrolls away and the menu is the bar at the top.
    const bar = viewport.width < 768 ? menu(page) : header(page);
    for (const id of ["PROTECTED_FILE", "NEEDS_CLARIFICATION"]) {
      await open(page, `#/rules/${id}`);
      const card = page.locator(`#rule-${id}`);
      await expect(card).toBeFocused();
      const title = card.getByRole("heading", { level: 3 });
      await expect(title).toBeInViewport({ ratio: 1 });
      expect((await box(title)).y, id).toBeGreaterThanOrEqual((await box(bar)).bottom);
      expect(await onTop(title), id).toBe(true);
    }
  });
}
