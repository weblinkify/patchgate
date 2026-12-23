import { defineConfig, devices } from "@playwright/test";

// Short check against the deployed site. SMOKE_URL is the production URL.
const baseURL = process.env.SMOKE_URL;
if (!baseURL) throw new Error("set SMOKE_URL to the deployed viewer URL");

export default defineConfig({
  testDir: "tests",
  testMatch: "smoke.spec.ts",
  retries: 2,
  reporter: "list",
  use: { baseURL, ...devices["Desktop Chrome"] },
});
