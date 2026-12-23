import { test, expect } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:8082" });
test("publisher link and O share the sanitized destination", async ({
  page,
  context,
}) => {
  const requests: string[] = [];
  const writes: string[] = [];
  await context.route("**/*", (route) => {
    const r = route.request();
    if (r.method() === "PUT") writes.push(r.url());
    if (r.url().startsWith("http://127.0.0.1:8082/")) return route.continue();
    requests.push(r.url() + (r.headers().referer ?? ""));
    return route.fulfill({
      contentType: "text/html",
      body: "<p>Destination</p>",
    });
  });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const row = page.locator("article").first();
  const link = row.getByRole("link");
  const url = "https://example.com/story/49";
  await expect(link).toHaveAttribute("href", url);
  async function open(action: () => Promise<void>) {
    const next = context.waitForEvent("page");
    await action();
    const tab = await next;
    await tab.waitForLoadState();
    expect(tab.url()).toBe(url);
    expect(await tab.evaluate(() => window.opener === null)).toBe(true);
    await tab.close();
  }
  await open(() => link.click());
  await row.locator("h2 button").focus();
  await open(() => page.keyboard.press("o"));
  await row.locator("h2 button").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("link")).toHaveAttribute("href", url);
  await open(() => page.keyboard.press("o"));
  await page.keyboard.press("Escape");
  await expect(row).toHaveClass("unread");
  const disabled = page.locator("article .unavailable-link").first();
  await disabled.hover();
  await expect(disabled.locator("[role=tooltip]")).toContainText(
    "No safe publisher link",
  );
  await disabled.focus();
  await page.keyboard.press("o");
  expect(writes).toEqual([]);
  expect(requests).toEqual([url, url, url]);
});
