import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://127.0.0.1:8082" });
for (const width of [1366, 360])
  test("read-only API preview " + width, async ({ page }) => {
    const writes: string[] = [];
    await page.setViewportSize({ width, height: 820 });
    await page.route("**/*", (route) => {
      const req = route.request();
      if (req.method() === "PUT") writes.push(req.url());
      return req.url().startsWith("http://127.0.0.1:8082/")
        ? route.continue()
        : route.abort();
    });
    await page.goto("/");
    await page.getByLabel("Owner password").fill("browser-fixture");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveTitle(/^\(40\)/);
    const info = page.getByRole("button", { name: "Connection information" });
    await expect(info).toHaveText("Mock API · Read only");
    await info.click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("No live Miniflux connection");
    await expect(dialog).toContainText("Connected");
    await page.keyboard.press("Escape");
    const rows = page.locator("article");
    const first = rows.first();
    await expect(rows).toHaveCount(30);
    await expect(
      first.getByRole("img", { name: "Not starred · Read only" }),
    ).toBeVisible();
    await first.locator("h2 button").focus();
    await page.keyboard.press("m");
    await page.keyboard.press("s");
    await page.keyboard.press("Enter");
    await expect(dialog.locator(".article-dates")).toContainText("Unavailable");
    await page.keyboard.press("Escape");
    expect(writes).toEqual([]);
    await page.route(
      "**/api/entries?*",
      (route) =>
        route.fulfill({
          status: 502,
          json: { detail: "Upstream authentication failed" },
        }),
      { times: 1 },
    );
    await page.getByLabel("Refresh", { exact: true }).click();
    await expect(page.getByText(/Showing articles from/)).toBeVisible();
    await expect(info).toHaveText("Authentication failed");
    await expect(rows).toHaveCount(30);
    await page.getByText("Retry").click();
    await expect(info).toHaveText("Mock API · Read only");
    await expect(page.getByRole("alert")).toHaveCount(0);
    await page.route(
      "**/api/counts?*",
      (route) =>
        route.fulfill({
          status: 502,
          json: { detail: "Counters unavailable" },
        }),
      { times: 1 },
    );
    await page.getByLabel("Refresh", { exact: true }).click();
    await expect(
      page.getByText("Some unread counts are unavailable."),
    ).toBeVisible();
    await expect(page).toHaveTitle("News Intelligence Reader");
    await expect(rows).toHaveCount(30);
    if (width === 360) await page.getByLabel("Navigation").click();
    await page.locator("nav").getByText("Business").click();
    await expect(page).toHaveTitle(/^\(6\) Business/);
    await expect(rows).toHaveCount(6);
    await page.screenshot({ path: "test-results/preview-" + width + ".png" });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.route(
      "**/api/entries?*",
      (route) =>
        route.fulfill({ status: 504, json: { detail: "Feed timed out" } }),
      { times: 1 },
    );
    if (width === 360) await page.getByLabel("Navigation").click();
    await page.locator("nav").getByText("Starred").click();
    await expect(page.getByRole("alert")).toContainText("Feed timed out");
    await expect(rows).toHaveCount(0);
  });
