import { defineConfig } from "@playwright/test";
import path from "node:path";
const output = process.env.LINQO_DEMO_OUTPUT;
if (!output || !path.isAbsolute(output))
  throw new Error(
    "Set LINQO_DEMO_OUTPUT to a private absolute directory outside the repository.",
  );
const repository = path.resolve(import.meta.dirname, "..");
const relative = path.relative(repository, path.resolve(output));
if (!relative.startsWith(".." + path.sep) && !path.isAbsolute(relative))
  throw new Error(
    "Demo screenshots/results must stay outside the Git repository.",
  );
const baseURL = process.env.LINQO_BROWSER_URL || "http://127.0.0.1:8080";
if (!/^http:\/\/(127\.0\.0\.1|localhost):[0-9]+$/.test(baseURL))
  throw new Error("Demo verification requires an explicit loopback preview.");
export default defineConfig({
  testDir: "tests/demo",
  workers: 1,
  retries: 0,
  timeout: 45000,
  outputDir: path.join(output, "test-results"),
  reporter: [
    ["list"],
    ["json", { outputFile: path.join(output, "browser-results.json") }],
  ],
  use: {
    baseURL,
    viewport: { width: 1440, height: 900 },
    locale: "en-US",
    browserName: "chromium",
    permissions: ["clipboard-read", "clipboard-write"],
    trace: "off",
  },
});
