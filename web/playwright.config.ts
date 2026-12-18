import { defineConfig } from "@playwright/test";

// The site and the API must already run (docker compose up, or `make web-e2e`).
// PW_CHROMIUM points at a preinstalled Chromium where the bundled one is absent.
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  retries: 0,
  use: {
    baseURL: process.env.E2E_SITE_URL ?? "http://localhost:3000",
    trace: "off",
    launchOptions: process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {},
  },
});
