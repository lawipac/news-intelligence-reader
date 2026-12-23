import { expect, test } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:8084" });
test("restricted writes, keyboard restoration and live diagnostics with a mock upstream", async ({
  page,
}) => {
  const puts: string[] = [];
  await page.route("**/*", async (r) => {
    const req = r.request();
    if (!req.url().startsWith("http://127.0.0.1:8084/")) return r.abort();
    if (req.method() === "PUT") {
      puts.push(new URL(req.url()).pathname);
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    return r.continue();
  });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const info = page.getByRole("button", { name: "Connection information" });
  await expect(info).toHaveText("Live · Test writes");
  const article = page
    .locator("article")
    .filter({ has: page.getByLabel("Mark as read (M)") });
  await expect(article).toHaveCount(1);
  const row = page
    .locator("article")
    .filter({ has: page.locator(".tools button") });
  await page
    .locator("article")
    .filter({ has: page.locator(".state-icon") })
    .first()
    .locator("h2 button")
    .focus();
  await page.setViewportSize({ width: 360, height: 820 });
  await page.keyboard.press("m");
  await page.keyboard.press("s");
  expect(puts).toEqual([]);
  await article.getByLabel("Mark as read (M)").click();
  await expect(info).toHaveText("Synchronizing…");
  await expect(page.getByLabel("Refresh", { exact: true })).toBeDisabled();
  await page.keyboard.press("s");
  await expect(page).toHaveTitle(/^\(39\)/);
  await expect(row).toHaveClass("read");
  await expect(page.locator("article")).toHaveCount(30);
  await row.locator("h2 button").focus();
  await page.setViewportSize({ width: 360, height: 820 });
  await page.keyboard.press("m");
  await expect(page).toHaveTitle(/^\(40\)/);
  await page.keyboard.press("s");
  await expect(row.getByLabel("Unstar article (S)")).toBeVisible();
  await row.locator("h2 button").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator(".article-dates")).toContainText("Last read");
  await expect(dialog.locator(".article-dates")).toContainText("Starred");
  await dialog.getByLabel("Unstar article (S)").click();
  await expect(
    dialog.getByLabel("Star article (S)", { exact: true }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await info.click();
  await expect(dialog).toContainText("Confirmed");
  await expect(dialog).toContainText("Available");
  await page.keyboard.press("Escape");
  expect(puts).toEqual(
    ["status", "status", "star", "star"].map((k) => "/api/entries/1/" + k),
  );
  await page.getByLabel("Refresh", { exact: true }).click();
  await expect(info).toHaveText("Live · Test writes");
  await expect(row).toHaveClass("unread");
  await expect(
    row.getByLabel("Star article (S)", { exact: true }),
  ).toBeVisible();
});
