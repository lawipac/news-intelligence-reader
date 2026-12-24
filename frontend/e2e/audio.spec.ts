import { test, expect } from "@playwright/test";
test("sample narration and regeneration", async ({ page }) => {
  let checks = 0;
  let plays = 0,
    regens = 0;
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== "http://127.0.0.1:8081") return route.abort();
    const p = url.pathname;
    if (p === "/api/auth/login") {
      const r = await route.fetch();
      return route.fulfill({
        response: r,
        json: {
          ...(await r.json()),
          audio: true,
          api_version: 2,
          capabilities: {
            audio: true,
            audio_preparation: true,
            batch_regeneration: true,
            audio_diagnostics: true,
          },
        },
      });
    }
    if (p === "/api/audio/status") {
      checks++;
      const id = route.request().postDataJSON().ids[0];
      return route.fulfill({
        json: { [id]: checks === 1 ? "generating" : "missing" },
      });
    }
    if (p.endsWith("/regenerate")) {
      regens++;
      return route.fulfill({ json: { state: "ready", clip: "second" } });
    }
    if (p.endsWith("/audio")) {
      plays++;
      return route.fulfill({ json: { state: "ready", clip: "first" } });
    }
    if (p === "/api/audio/first")
      return route.fulfill({ body: "bad", contentType: "audio/wav" });
    return route.continue();
  });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const item = page.locator("article").first();
  await expect.poll(() => checks).toBeGreaterThanOrEqual(2);
  await item.getByLabel("Regenerate narration without playing").click();
  await expect(page.getByText("Narration regenerated.")).toBeVisible();
  expect(plays).toBe(0);
  await item.getByLabel("Play cached narration").click();
  await expect.poll(() => plays).toBe(1);
  expect(regens).toBe(1);
  await page.setViewportSize({ width: 360, height: 800 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
});

test("old audio backend leaves reading available with recovery instructions", async ({
  page,
}) => {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== "http://127.0.0.1:8081") return route.abort();
    if (url.pathname === "/api/auth/login") {
      const response = await route.fetch();
      return route.fulfill({
        response,
        json: { ...(await response.json()), audio: true },
      });
    }
    return route.continue();
  });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText(/Restart the Reader backend/)).toBeVisible();
  await expect(page.locator("article")).toHaveCount(30);
  await expect(
    page.getByRole("button", { name: "Prepare", exact: true }),
  ).toHaveCount(0);
});
