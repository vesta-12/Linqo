// Opt-in acceptance against a clean local stack. No mocks or database seeding.
import { chromium, expect } from "@playwright/test";
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import assert from "node:assert/strict";

const [origin, output] = process.argv.slice(2);
assert.match(origin, /^http:\/\/(127\.0\.0\.1|localhost):[0-9]+$/);
assert(output, "Supply an empty output directory outside Git.");
await mkdir(output, { recursive: false });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 960 }, locale: "en-US" });
const data = { started: new Date().toISOString(), redirects: [], statuses: [] };
const button = (name) => page.getByRole("button", { name, exact: true });
const posted = (path) => page.waitForResponse(
  (r) => r.url() === origin + path && r.request().method() === "POST",
);
async function get(path) {
  const r = await page.request.get(origin + path);
  assert.equal(r.status(), 200, path);
  return r.json();
}
async function capture(name) {
  await page.screenshot({ path: join(output, name + ".png"), fullPage: true, animations: "disabled" });
}
try {
  const system = await get("/api/v1/status");
  assert.equal(system.status, "up");
  for (const resource of ["links", "reports"]) {
    const collection = await get("/api/v1/" + resource);
    assert.equal(collection.items.length, 0, "Requires an empty acceptance stack");
  }
  await page.goto(origin + "/links");
  await button("Create link").first().click();
  const destination = "https://example.org/linqo/acceptance";
  await page.getByLabel("Destination URL").fill(destination);
  const creation = posted("/api/v1/links");
  await page.getByRole("dialog").getByRole("button", { name: "Create link", exact: true }).click();
  const created = await creation;
  data.created = created.status();
  assert.equal(data.created, 201);
  const { code, short_url } = await created.json();
  data.code = code;
  assert.equal(short_url, origin + "/r/" + code);
  await button("Done").click();
  await expect(page.locator(".link-row").first()).toContainText(code);
  await capture("links");
  const start = performance.now();
  for (let i = 0; i < 12; i++) {
    const r = await page.request.get(short_url, { maxRedirects: 0 });
    assert.equal(r.status(), 302);
    assert.equal(r.headers().location, destination);
    data.redirects.push([r.status(), r.headers()["x-served-by"]]);
  }
  const path = "/api/v1/links/" + code;
  await expect.poll(async () => {
    data.analytics = await get(path + "/analytics");
    return data.analytics.total_clicks;
  }, { timeout: 30000 }).toBe(data.redirects.length);
  data.clicksToAnalyticsMs = Math.round(performance.now() - start);
  assert.deepEqual(new Set(data.redirects.map((r) => r[1])), new Set(["api-1", "api-2"]));
  await page.goto(origin + "/analytics?code=" + code);
  await expect(page.locator(".metric-main strong")).toHaveText(String(data.redirects.length));
  await page.getByText("View daily data", { exact: true }).click();
  await expect(page.locator(".data-table tbody tr").first()).toBeVisible();
  await capture("analytics");
  await page.goto(origin + "/reports");
  await button("Generate report").first().click();
  await page.getByRole("combobox", { name: "Link", exact: true }).click();
  await page.getByRole("option").filter({ hasText: code }).click();
  const receipt = posted(path + "/reports");
  const requested = performance.now();
  await page.getByRole("dialog").getByRole("button", { name: "Generate report" }).click();
  const accepted = await receipt;
  data.accepted = accepted.status();
  assert.equal(data.accepted, 202);
  const { job_id: id, status_url } = await accepted.json();
  data.job = id;
  const jobPath = "/api/v1/reports/" + id;
  assert.equal(status_url, origin + jobPath);
  await expect.poll(async () => {
    const job = await get(jobPath);
    assert.equal(job.code, code);
    data.statuses.push([job.status, Math.round(performance.now() - requested)]);
    if (job.status === "completed") {
      data.generationMs = Date.parse(job.completed_at) - Date.parse(job.requested_at);
    }
    return job.status;
  }, { timeout: 60000, intervals: [50, 100, 200, 500] }).toBe("completed");
  await expect(button("Download CSV")).toBeVisible({ timeout: 30000 });
  await capture("report");
  const event = page.waitForEvent("download");
  await button("Download CSV").click();
  const download = await event;
  assert.equal(download.suggestedFilename(), "linqo-report-" + id + ".csv");
  const bytes = await readFile(await download.path());
  const [header, ...lines] = bytes.toString("utf8").trimEnd().split("\n");
  assert.equal(header, "job_id,code,snapshot_at,date,clicks,total_clicks");
  assert.deepEqual(lines.map((line) => {
    const [job, link, snapshot, date, clicks, total] = line.split(",");
    assert.equal(job, id);
    assert.equal(link, code);
    assert(Number.isFinite(Date.parse(snapshot)));
    assert.equal(Number(total), data.redirects.length);
    return { date, clicks: Number(clicks) };
  }), data.analytics.daily_clicks);
  data.csv = { bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") };
  await writeFile(join(output, "report.csv"), bytes);
  await page.goto(origin + "/system");
  await expect(page.getByText("All systems operational", { exact: true })).toBeVisible();
  await expect(page.locator(".system-row")).toHaveCount(9);
  await expect(page.getByText("Alive and consuming clicks and reports")).toBeVisible();
  const status = await get("/api/v1/status");
  assert.equal(status.status, "up");
  data.components = status.components.map(({ name, status, details }) => ({ name, status, details }));
  await capture("system");
  data.result = "PASS";
} finally {
  await writeFile(join(output, "result.json"), JSON.stringify(data, null, 2) + "\n");
  await browser.close();
}
