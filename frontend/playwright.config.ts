import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests/browser",
  workers: 1,
  fullyParallel: false,
  timeout: 45000,
  retries: 0,
  reporter: [
    ["list"],
    [
      "json",
      {
        outputFile:
          process.env.LINQO_BROWSER_RESULT ||
          "../logs/frontend/playwright.json",
      },
    ],
  ],
  use: {
    baseURL: process.env.LINQO_BROWSER_URL,
    viewport: { width: 1440, height: 900 },
    browserName: "chromium",
    permissions: ["clipboard-read", "clipboard-write"],
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
