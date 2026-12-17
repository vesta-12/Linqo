import { test, expect } from "@playwright/test";
import { createHash } from "node:crypto";
import { mkdir, readFile } from "node:fs/promises";
const fixture = JSON.parse(process.env.LINQO_BROWSER_FIXTURE || "{}");
const shots = "../logs/frontend/screenshots";
async function capture(page: import("@playwright/test").Page, name: string) {
  await mkdir(shots, { recursive: true });
  await page.waitForTimeout(220);
  await page.screenshot({
    path: `${shots}/${name}.png`,
    fullPage: name.includes("system") || name === "analytics",
  });
}
test("empty workspace is honest", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByText("Your next great link starts here"),
  ).toBeVisible();
  await expect(page.getByText("0 links loaded")).toBeVisible();
  await capture(page, "empty");
});
test("journey real create, list, copy, details, analytics, reports, CSV and system", async ({
  page,
  context,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    // Without monitoring, /api/v1/status fails by design and Chromium logs it.
    if (m.location().url.endsWith("/api/v1/status")) return;
    if (m.type() === "error") errors.push(m.text());
  });
  await page.goto("/links");
  await expect(page.locator(".link-row")).toHaveCount(20);
  await capture(page, "links");
  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.locator(".link-row")).toHaveCount(23);
  await page.getByRole("button", { name: "Create link", exact: true }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await capture(page, "create-dialog");
  await page
    .getByLabel("Destination URL")
    .fill("https://example.org/browser-created");
  const created = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/links") && r.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Create link", exact: true })
    .last()
    .click();
  const response = await created;
  expect(response.status()).toBe(201);
  const link = await response.json();
  await expect(page.getByText("Your link is ready")).toBeVisible();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Copy short URL" })
    .click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    link.short_url,
  );
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await expect(page.locator(".link-row").first()).toContainText(link.code);
  await page.getByRole("button", { name: "Details for " + link.code }).click();
  await expect(page.getByRole("dialog")).toContainText(
    "https://example.org/browser-created",
  );
  await capture(page, "link-details");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByLabel("Look up short code").fill(fixture.code);
  await page.getByRole("button", { name: "Find link", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText(String(fixture.clicks));
  await page.getByRole("link", { name: "View analytics" }).click();
  await expect(page.locator(".metric-main strong")).toHaveText(
    String(fixture.clicks),
  );
  await expect(page.getByText("All available data · UTC")).toBeVisible();
  await page.locator(".chart-wrap svg rect").last().hover();
  await expect(page.locator(".chart-tooltip")).toContainText("41 clicks");
  await capture(page, "analytics");
  await page.getByText("View daily data", { exact: true }).click();
  await expect(page.locator(".data-table tbody tr")).toHaveCount(14);
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await page
    .getByRole("button", { name: "Generate report", exact: true })
    .click();
  await page.getByRole("combobox", { name: "Link", exact: true }).click();
  await page.getByRole("option").filter({ hasText: fixture.code }).click();
  const receipt = page.waitForResponse(
    (r) => r.url().endsWith("/reports") && r.request().method() === "POST",
  );
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Generate report" })
    .click();
  expect((await receipt).status()).toBe(202);
  await expect(page.locator(".selected-report")).toContainText("Pending");
  await page.waitForTimeout(2400);
  await expect(page.locator(".selected-report")).toContainText("Pending");
  await capture(page, "reports");
  const downloadEvent = page.waitForEvent("download");
  await page
    .getByRole("button", {
      name: "Download report " + fixture.job,
      exact: true,
    })
    .click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toBe(`linqo-report-${fixture.job}.csv`);
  const bytes = await readFile((await download.path())!);
  expect(createHash("sha256").update(bytes).digest("hex")).toBe(
    fixture.csv_sha256,
  );
  await page.getByRole("link", { name: "System", exact: true }).click();
  await expect(page.getByText("Ready to serve", { exact: true })).toBeVisible();
  await expect(
    page.locator(".system-row").filter({ hasText: "Analytics Worker" }),
  ).toContainText("Unknown");
  await expect(
    page.locator(".system-row").filter({ hasText: "MinIO" }),
  ).toContainText("Unknown");
  await capture(page, "system");
  const apiError = await context.request.get("/api/v1/does-not-exist");
  expect(apiError.status()).toBe(404);
  expect(apiError.headers()["content-type"]).toContain("application/json");
  const redirect = await context.request.get("/r/ZZZZZZZZ", {
    maxRedirects: 0,
  });
  expect(redirect.status()).toBe(404);
  expect(redirect.headers()["content-type"]).toContain("application/json");
  expect(errors).toEqual([]);
});
for (const [width, height] of [
  [1920, 1080],
  [1440, 900],
  [1280, 800],
  [1024, 768],
  [390, 844],
]) {
  test(`responsive ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    for (const route of [
      "/links",
      "/analytics?code=" + fixture.code,
      "/reports",
      "/system",
    ]) {
      await page.goto(route);
      await expect(page.locator("h1")).toBeVisible();
      await page.waitForTimeout(350);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      await capture(
        page,
        `responsive-${width}-${route.split("?")[0].slice(1)}`,
      );
    }
    if (width === 390) {
      await page.goto("/links");
      await expect(page.locator(".link-identity").first()).toBeVisible();
      expect(
        (await page.locator(".link-identity").first().boundingBox())!.width,
      ).toBeGreaterThan(240);
      await page
        .getByRole("button", { name: "Open navigation", exact: true })
        .click();
      await page.getByRole("link", { name: "Links", exact: true }).click();
      await expect(page.locator(".sidebar")).not.toHaveClass(/is-open/);
      await page
        .getByRole("button", { name: "Create link", exact: true })
        .click();
      const box = await page.getByRole("dialog").boundingBox();
      expect(box!.width).toBeLessThan(width);
      expect(box!.x).toBeGreaterThanOrEqual(0);
      await capture(page, "mobile-dialog");
      await page.keyboard.press("Escape");
      await capture(page, "mobile");
    }
  });
}
test("broker-down shows measured failures without inventing worker health", async ({
  page,
}) => {
  await page.goto("/system");
  await expect(page.getByText("Dependencies need attention")).toBeVisible();
  await expect(
    page.locator(".system-row").filter({ hasText: "RabbitMQ" }),
  ).toContainText("Down");
  await expect(
    page.locator(".system-row").filter({ hasText: "Analytics Worker" }),
  ).toContainText("Unknown");
  await capture(page, "broker-down");
});
test("database-down is an error rather than a fake empty collection", async ({
  page,
}) => {
  await page.goto("/links");
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByText("Your next great link starts here")).toHaveCount(
    0,
  );
  await capture(page, "database-down");
});
