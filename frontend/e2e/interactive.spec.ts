import { expect, test } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:8085" });
test("interactive confirmation unlocks before coalesced counts finish", async ({
  page,
}) => {
  let writes = 0,
    reads = 0;
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/*", async (route) => {
    const req = route.request();
    if (!req.url().startsWith("http://127.0.0.1:8085/")) return route.abort();
    if (req.method() === "PUT") writes++;
    if (req.url().endsWith("/api/counts")) {
      reads++;
      await held;
    }
    await route.continue();
  });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const badge = page.locator(".badge");
  await expect(badge).toHaveText("Live · Interactive");
  const first = page.locator("article").first();
  await first.getByLabel("Star article (S)", { exact: true }).click();
  await expect(first.getByLabel("Unstar article (S)")).toBeVisible();
  await expect.poll(() => reads).toBe(1);
  await expect(badge).toBeEnabled();
  await expect(page.getByLabel("Refresh", { exact: true })).toBeEnabled();
  release();
  await expect(page.locator("nav button").nth(2).locator("sup")).toContainText(
    "11",
  );
  await first.getByLabel("Unstar article (S)").click();
  await expect(
    first.getByLabel("Star article (S)", { exact: true }),
  ).toBeVisible();
  await expect(page.locator("nav button").nth(2).locator("sup")).toContainText(
    "10",
  );
  expect(writes).toBe(2);
});
