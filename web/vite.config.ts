import { readFileSync } from "node:fs";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The preview server sends the same security headers as Vercel, so Playwright tests the real CSP.
type VercelHeaders = { headers: { source: string; headers: { key: string; value: string }[] }[] };
const vercel = JSON.parse(readFileSync(new URL("./vercel.json", import.meta.url), "utf8")) as VercelHeaders;
const headers = Object.fromEntries((vercel.headers[0]?.headers ?? []).map((h) => [h.key, h.value]));
delete headers["Strict-Transport-Security"]; // localhost is plain HTTP
headers["Content-Security-Policy"] = (headers["Content-Security-Policy"] ?? "").replace("; upgrade-insecure-requests", "");

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { sourcemap: false, assetsInlineLimit: 0 },
  preview: { headers },
});
