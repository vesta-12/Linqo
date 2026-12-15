import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { readFile, mkdir } from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
const output = process.env.LINQO_DEMO_OUTPUT!;
if (!process.env.LINQO_DEMO_MANIFEST)
  throw new Error("Set LINQO_DEMO_MANIFEST to the private seeder result.");
const manifest = JSON.parse(
  readFileSync(process.env.LINQO_DEMO_MANIFEST, "utf8"),
);
const errors = new WeakMap<Page, string[]>();
test.beforeEach(async ({ page }) => {
  const list: string[] = [];
  errors.set(page, list);
  page.on("pageerror", (e) => list.push(e.message));
  page.on("console", (m) => {
    // Without monitoring, /api/v1/status fails by design and Chromium logs it.
    if (m.location().url.endsWith("/api/v1/status")) return;
    if (m.type() === "error") list.push(m.text());
  });
});
test.afterEach(async ({ page }) => {
  expect(errors.get(page)).toEqual([]);
});
async function capture(page: Page, name: string, fullPage = false) {
  await mkdir(output, { recursive: true });
  await page.waitForTimeout(220);
  await page.screenshot({ path: path.join(output, name + ".png"), fullPage });
}
async function allLinks(page: Page) {
  for (let i = 0; i < 20; i++) {
    const more = page.getByRole("button", { name: "Load more", exact: true });
    if (!(await more.isVisible())) return;
    const before = await page.locator(".link-row").count();
    await more.click();
    await expect
      .poll(() => page.locator(".link-row").count())
      .toBeGreaterThan(before);
  }
  throw Error("Pagination exceeded demo bound");
}

test("demo populated links: real pagination, copy, long destination and details", async ({
  page,
  request,
}) => {
  await page.goto("/links");
  await expect(page.locator(".link-row")).toHaveCount(20);
  await allLinks(page);
  for (let i = 1; i <= 25; i++)
    await expect(
      page.getByRole("button", {
        name: "Details for Dm6A" + String(i).padStart(4, "0"),
      }),
    ).toHaveCount(1);
  await page.evaluate(() => scrollTo(0, 0));
  await capture(page, "links-populated");
  const row = page.locator(".link-row").filter({ hasText: "Dm6A0025" });
  const response = await request.get("/api/v1/links/Dm6A0025");
  expect(response.ok()).toBe(true);
  const link = await response.json();
  await row.getByRole("button", { name: "Copy short URL" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    link.short_url,
  );
  await row.getByRole("button", { name: "Details for Dm6A0025" }).click();
  await expect(page.getByRole("dialog")).toContainText(link.original_url);
  expect(
    await page
      .getByRole("dialog")
      .evaluate((e) => e.scrollWidth <= e.clientWidth),
  ).toBe(true);
  await capture(page, "long-link-details");
  await page.keyboard.press("Escape");
});
for (const [code, name] of [
  ["Dm6A0001", "analytics-high"],
  ["Dm6A0004", "analytics-low"],
  ["Dm6A0025", "analytics-empty"],
]) {
  test(
    "demo " + name + " comes from the actual analytics endpoint",
    async ({ page, request }) => {
      const response = await request.get(`/api/v1/links/${code}/analytics`);
      expect(response.ok()).toBe(true);
      const data = await response.json();
      expect(data.total_clicks).toBe(
        data.daily_clicks.reduce(
          (sum: number, d: { clicks: number }) => sum + d.clicks,
          0,
        ),
      );
      await page.goto("/analytics?code=" + code);
      await expect(page.locator(".metric-main strong")).toHaveText(
        data.total_clicks.toLocaleString("en-US"),
      );
      if (data.daily_clicks.length) {
        const last = data.daily_clicks.at(-1);
        await page.locator(".chart-wrap svg rect").last().hover();
        await expect(page.locator(".chart-tooltip")).toContainText(last.date);
        await expect(page.locator(".chart-tooltip")).toContainText(
          last.clicks.toLocaleString("en-US") + " clicks",
        );
      } else {
        await expect(page.getByText("No daily data yet")).toBeVisible();
        await expect(page.getByText("No events processed yet")).toBeVisible();
      }
      await capture(page, name, true);
    },
  );
}
test("demo custom dropdown supports keyboard and report-dialog Escape without overflow", async ({
  page,
}) => {
  await page.goto("/analytics");
  await page.getByRole("button", { name: "More links" }).click();
  const combo = page.getByRole("combobox", { name: "Link" });
  await combo.click();
  await capture(page, "link-dropdown");
  await page.keyboard.type("Dm6A0001");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/code=Dm6A0001/);
  await page.goto("/reports");
  await page
    .getByRole("button", { name: "Generate report", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "More links" }).click();
  await dialog.getByRole("combobox", { name: "Link" }).click();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeVisible();
  await expect(page.getByRole("listbox")).toHaveCount(0);
  await dialog.getByRole("combobox", { name: "Link" }).click();
  await page.getByRole("option").filter({ hasText: "Dm6A0003" }).click();
  await expect(dialog.getByRole("combobox")).toContainText("Dm6A0003");
  expect(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(
    true,
  );
  await capture(page, "report-dialog");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});
test("demo reports mixed states and completed details download actual matching CSV", async ({
  page,
}) => {
  await page.goto("/reports");
  for (const state of ["Pending", "Processing", "Completed", "Failed"])
    await expect(
      page.locator(".report-row .status").filter({ hasText: state }).first(),
    ).toBeVisible();
  await capture(page, "reports-mixed", true);
  const file = manifest.downloads[0];
  await page.goto("/reports?job=" + file.job_id);
  await expect(page.locator(".selected-report")).toContainText("Completed");
  await expect(page.locator(".report-metadata")).toContainText("Snapshot");
  await capture(page, "completed-report", true);
  const event = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download CSV", exact: true }).click();
  const download = await event;
  expect(download.suggestedFilename()).toBe(`linqo-report-${file.job_id}.csv`);
  expect(
    createHash("sha256")
      .update(await readFile((await download.path())!))
      .digest("hex"),
  ).toBe(file.sha256);
});
test("demo System keeps actual probe states and honest unknown components", async ({
  page,
}) => {
  await page.goto("/system");
  await expect(page.getByText("Ready to serve", { exact: true })).toBeVisible();
  for (const name of [
    "Analytics Worker",
    "MinIO",
    "Serverless Function",
    "Monitoring Service",
  ])
    await expect(
      page.locator(".system-row").filter({ hasText: name }),
    ).toContainText("Unknown");
  await capture(page, "system", true);
});
for (const [width, height] of [
  [1440, 900],
  [1024, 768],
  [390, 844],
]) {
  test(`demo responsive ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    for (const route of [
      "/links",
      "/analytics?code=Dm6A0001",
      "/reports",
      "/system",
    ]) {
      await page.goto(route);
      await expect(page.locator("h1")).toBeVisible();
      await page.waitForTimeout(150);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      await expect(page.locator(".breadcrumb strong")).toHaveText(
        await page.locator("h1").innerText(),
      );
    }
    if (width === 390) {
      await page.goto("/links");
      await expect(page.locator(".link-row").first()).toBeVisible();
      expect(
        (await page.locator(".link-identity").first().boundingBox())!.width,
      ).toBeGreaterThan(240);
      await capture(page, "mobile");
      await page.goto("/analytics?code=Dm6A0001");
      await page.getByRole("combobox", { name: "Link" }).click();
      const box = await page.getByRole("listbox").boundingBox();
      expect(box!.x + box!.width).toBeLessThanOrEqual(width);
      await capture(page, "mobile-dropdown");
      await page.keyboard.press("Escape");
    }
  });
}
