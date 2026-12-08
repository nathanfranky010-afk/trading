import { defineConfig, devices } from "@playwright/test";

import { PREVIEW_HOST, PREVIEW_ORIGIN, PREVIEW_PORT } from "./tests/e2e/preview.ts";

const preview = `npx vite preview --host ${PREVIEW_HOST} --port ${PREVIEW_PORT} --strictPort`;

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 30_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  // Stay at 0 in CI. A retry that then passes would hide an intermittent failure.
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: PREVIEW_ORIGIN,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
  webServer: {
    command: process.env.CI ? preview : `npm run build && ${preview}`,
    url: `${PREVIEW_ORIGIN}/desk/`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
