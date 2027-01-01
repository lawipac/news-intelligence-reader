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
    await page.screenshot({ path: "test-results/reader-" + width + ".png" });
    if (width < 760) await page.getByLabel("Navigation").click();
    const help = page.getByRole("button", { name: "Show keyboard shortcuts" });
    await help.click();
    const panel = page.getByRole("dialog", { name: "Keyboard shortcuts" });
    await expect(panel.locator("kbd")).toHaveText([
      "T",
      "Shift + T",
      "B",
      "Alt + T",
      "J",
      "K",
      "Enter",
      "N",
      "P",
      "M",
      "S",
      "O",
      "Esc",
    ]);
    await page.keyboard.press("j");
    await expect(panel.getByLabel("Close shortcut help")).toBeFocused();
    await page.screenshot({ path: "test-results/shortcuts-" + width + ".png" });
    await page.keyboard.press("Escape");
    await expect(help).toBeFocused();
    const toggle = page.getByRole("checkbox", { name: "Keyboard shortcuts" });
    await toggle.uncheck();
    await help.click();
    await panel.getByLabel("Close shortcut help").click();
    await expect(toggle).not.toBeChecked();
    await toggle.check();
    if (width < 760) await page.getByLabel("Navigation").click();
    const top = articles.first();
    const remaining = page.locator("h1 .remaining-unread");
    await expect(remaining).toContainText("40 unread remaining");
    await top.getByLabel("Mark as read (M)").click();
    await expect(page).toHaveTitle(/^\(39\)/);
    await expect(remaining).toContainText("39 unread remaining");
    await top.getByLabel("Mark as unread (M)").click();
    await expect(page).toHaveTitle(/^\(40\)/);
    await expect(remaining).toContainText("40 unread remaining");
    await page.getByText("Load more").click();
    await expect(articles).toHaveCount(40);
    const heading = articles.last().locator("h2 button");
    await heading.focus();
    await heading.press("Enter");
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(heading).toBeFocused();
    if (width < 760) await page.getByLabel("Navigation").click();
    await page
      .locator("nav")
      .getByRole("button", { name: /^Business/ })
      .click();
    await expect(articles).toHaveCount(6);
    if (width < 760) await page.getByLabel("Navigation").click();
    await page
      .locator("nav")
      .getByRole("button", { name: /^Starred/ })
      .click();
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
    await page.getByLabel("Refresh", { exact: true }).click();
    await page.getByText("Retry").click();
    await expect(articles).toHaveCount(2);
    await page.getByLabel("Sign out").click();
    await expect(page.getByLabel("Owner password")).toBeVisible();
  });

test("confirmed updates retain rows, synchronize detail and recover a lost response", async ({
  page,
}) => {
  await page.route("**/*", (route) =>
    route.request().url().startsWith("http://127.0.0.1:8081/")
      ? route.continue()
      : route.abort(),
  );
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveTitle(/^\(40\)/);
  const rows = page.locator("article");
  const first = rows.first();
  const head = first.locator("h2 button");
  await page.keyboard.press("j");
  await expect(head).toBeFocused();
  await page.keyboard.press("m");
  await expect(page).toHaveTitle(/^\(39\)/);
  await expect(first).toHaveClass("read");
  await expect(rows).toHaveCount(30);
  await page.getByText("Load more").click();
  await expect(rows).toHaveCount(40);
  await first.getByLabel("Mark as unread (M)").hover();
  await expect(first.locator("[role=tooltip]:visible")).toContainText("Read ");
  await head.click();
  const dialog = page.getByRole("dialog");
  const dates = dialog.locator(".article-dates");
  await expect(dates.locator("dt")).toHaveText(["Published", "Last read"]);
  await expect(dates.locator("dd")).toHaveText([/\d{4}/, /\d{4}/]);
  await dialog.getByLabel("Mark as unread (M)").click();
  await expect(page).toHaveTitle(/^\(40\)/);
  await page.keyboard.press("s");
  await expect(dialog.getByLabel("Unstar article (S)")).toBeVisible();
  await expect(dates.locator("dt")).toHaveText([
    "Published",
    "Last read",
    "Starred",
  ]);
  await expect(dates.locator("dd")).toHaveText([/\d{4}/, /\d{4}/, /\d{4}/]);
  await page.screenshot({ path: "test-results/article-dates.png" });
  await page.keyboard.press("s");
  await expect(dates.locator("dt")).toHaveText(["Published", "Last read"]);
  await page.keyboard.press("s");
  await expect(dates.locator("dt")).toHaveCount(3);
  await page.keyboard.press("Escape");
  await expect(first.getByLabel("Unstar article (S)")).toBeVisible();
  let release!: () => void;
  const wait = new Promise<void>((resolve) => (release = resolve));
  await page.route(
    "**/entries/49/star",
    async (route) => {
      await route.fetch();
      await wait;
      await route.abort();
    },
    { times: 1 },
  );
  await first.getByLabel("Unstar article (S)").click();
  await expect(page.getByLabel("Refresh", { exact: true })).toBeDisabled();
  release();
  await first.getByText("Check state").click();
  await expect(
    first.getByLabel("Star article (S)", { exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("Refresh", { exact: true })).toBeEnabled();
  await page.locator("nav").getByText("Business").click();
  await expect(page).toHaveTitle(/^\(6\) Business/);
  await first.getByLabel("Mark as read (M)").click();
  await expect(page).toHaveTitle(/^\(5\) Business/);
  await expect(
    page.locator("nav button").filter({ hasText: "Business" }).locator("sup"),
  ).toHaveText(/5/);
  await expect(rows).toHaveCount(6);
  await page.getByLabel("Refresh", { exact: true }).click();
  await expect(rows).toHaveCount(5);
  await page.locator("nav").getByText("All articles").click();
  await first.getByLabel("Mark as unread (M)").click();
  await expect(page).toHaveTitle(/^\(6\) Business/);
  await page.locator("nav").getByText("Starred").click();
  await expect(rows).toHaveCount(2);
  await first.getByLabel("Unstar article (S)").click();
  await expect(
    first.getByLabel("Star article (S)", { exact: true }),
  ).toBeVisible();
  await expect(rows).toHaveCount(2);
  await expect(page).toHaveTitle(/^Business — Starred/);
  await first.getByLabel("Star article (S)", { exact: true }).click();
  await expect(page).toHaveTitle(/^\(1\) Business — Starred/);
});
