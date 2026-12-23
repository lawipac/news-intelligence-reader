import { test, expect } from "@playwright/test";
for (const width of [1366, 360])
  test("reader " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.route("**/*", (route) =>
      route.request().url().startsWith("http://127.0.0.1:8081/")
        ? route.continue()
        : route.abort(),
    );
    await page.goto("/");
    await page.getByLabel("Owner password").fill("browser-fixture");
    await page.getByRole("button", { name: "Sign in" }).click();
    const articles = page.locator("article");
    await expect(articles).toHaveCount(30);
    await expect(articles.first()).toContainText("Future");
    await page.getByText("Load more").click();
    await expect(articles).toHaveCount(40);
    const heading = articles.last().getByRole("button");
    await heading.focus();
    await heading.press("Enter");
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(heading).toBeFocused();
    if (width < 760) await page.getByLabel("Navigation").click();
    await page.getByRole("button", { name: "Business", exact: true }).click();
    await expect(articles).toHaveCount(6);
    if (width < 760) await page.getByLabel("Navigation").click();
    await page.getByRole("button", { name: "Starred" }).click();
    await expect(articles).toHaveCount(2);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.route(
      "**/api/entries?*",
      (route) =>
        route.fulfill({ status: 502, json: { detail: "Unavailable" } }),
      { times: 1 },
    );
    await page.getByLabel("Refresh").click();
    await page.getByText("Retry").click();
    await expect(articles).toHaveCount(2);
    await page.getByLabel("Sign out").click();
    await expect(page.getByLabel("Owner password")).toBeVisible();
  });
