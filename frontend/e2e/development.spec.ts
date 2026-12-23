import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://127.0.0.1:8083" });
for (const width of [1366, 360])
  test("synthetic development Reader " + width, async ({ page }) => {
    const writes: string[] = [];
    await page.setViewportSize({ width, height: 820 });
    await page.route("**/*", (route) => {
      const req = route.request();
      if (
        req.method() === "PUT" ||
        !req.url().startsWith("http://127.0.0.1:8083/")
      ) {
        writes.push(req.url());
        return route.abort();
      }
      return route.continue();
    });
    await page.goto("/");
    await page.getByLabel("Owner password").fill("browser-fixture");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveTitle(/^\(40\)/);
    const info = page.getByRole("button", { name: "Connection information" });
    await expect(info).toHaveText("Live · Read only");
    await info.click();
    const dialog = page.getByRole("dialog");
    for (const s of ["dev", "2.3.5", "native category totals"])
      await expect(dialog).toContainText(s);
    await page.keyboard.press("Escape");
    const rows = page.locator("article");
    await page.getByText("Load more").click();
    await expect(rows).toHaveCount(40);
    const target = rows.nth(33);
    await target.locator("h2 button").focus();
    await page.keyboard.press("Enter");
    await expect(dialog.locator("dt")).toContainText([
      "Published",
      "Retrieved",
    ]);
    await expect(dialog.locator(".article-dates")).not.toContainText(
      "Last read",
    );
    await expect(dialog.locator(".prose")).toBeVisible();
    await page.keyboard.press("m");
    await page.keyboard.press("s");
    await page.keyboard.press("n");
    await expect(dialog.locator("h2")).toHaveText(
      await rows.nth(34).locator("h2").innerText(),
    );
    await page.keyboard.press("p");
    await expect(dialog.locator("h2")).toHaveText(
      await target.locator("h2").innerText(),
    );
    await page.keyboard.press("Escape");
    await expect(target.locator("h2 button")).toBeFocused();
    const top = () => target.evaluate((el) => el.getBoundingClientRect().top);
    const before = await top();
    const refresh = page.getByLabel("Refresh", { exact: true });
    await refresh.click();
    await expect(info).toHaveText("Live · Read only");
    await expect(rows).toHaveCount(40);
    expect(Math.abs((await top()) - before)).toBeLessThan(4);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.route(
      "**/api/entries?*",
      (r) => r.fulfill({ status: 504, json: { detail: "Feed timed out" } }),
      { times: 1 },
    );
    await refresh.click();
    await expect(page.getByText(/^Showing articles from/)).toBeVisible();
    await expect(rows).toHaveCount(40);
    await page.route(
      "**/api/entries?*",
      async (r) => {
        const response = await r.fetch();
        const data = await response.json();
        await r.fulfill({
          json: { ...data, total: 1, items: data.items.slice(0, 1) },
        });
      },
      { times: 1 },
    );
    await refresh.click();
    await expect(rows).toHaveCount(1);
    await page.getByText("Return to beginning").click();
    await expect(page.getByText("Return to beginning")).toHaveCount(0);
    await page.route(
      "**/api/connection",
      (r) =>
        r.fulfill({
          status: 401,
          json: { detail: "Miniflux account mismatch" },
        }),
      { times: 1 },
    );
    await refresh.click();
    await expect(page.getByRole("alert")).toContainText(
      "Miniflux account mismatch",
    );
    await expect(rows).toHaveCount(0);
    await expect(page).toHaveTitle("News Intelligence Reader");
    expect(writes).toEqual([]);
  });

test("expired local session clears the open article", async ({ page }) => {
  await page.route("**/api/connection", async (r) => {
    const response = await r.fetch();
    return r.fulfill({ json: { ...(await response.json()), remaining: 3 } });
  });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.locator("article h2 button").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Session expired");
  await expect(page.locator("article")).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
