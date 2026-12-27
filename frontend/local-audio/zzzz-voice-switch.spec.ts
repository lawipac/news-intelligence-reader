import { test, expect } from "@playwright/test";
test("switch to Daniel and replace a selected recording", async ({ page }) => {
  const origin = "http://127.0.0.1:8082";
  await page.route("**/*", (r) =>
    r
      .request()
      .url()
      .startsWith(origin + "/")
      ? r.continue()
      : r.abort(),
  );
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  page.setDefaultTimeout(8000);
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await btn("Sign in").click();
  const item = page.locator("article").first();
  await item.getByLabel("Regenerate narration without playing").click();
  await expect(page.locator(".listen-message")).toContainText(
    "Narration regenerated.",
    { timeout: 15000 },
  );
  const voice = async () => {
    const response = await page.request.post("/api/audio/metadata", {
      headers: { origin, "x-reader": "1" },
      data: { ids: [49] },
    });
    return (await response.json())[49].voice;
  };
  expect(await voice()).toBe("bf_alice");
  await btn("Audio settings").click();
  await page
    .getByRole("combobox", { name: /^Voice/ })
    .selectOption("bm_daniel");
  await btn("Save preferences").click();
  await expect(
    page.getByRole("dialog", { name: "Audio settings" }),
  ).not.toBeVisible();
  expect(
    (await (await page.request.get("/api/audio/preferences")).json()).voice,
  ).toBe("bm_daniel");
  expect(await voice()).toBe("bf_alice");
  await btn("Prepare").click();
  const panel = page.getByRole("dialog", { name: "Prepare audio" });
  await panel.getByRole("combobox").first().selectOption("selected");
  await panel.locator(".choices input").first().check();
  page.once("dialog", (d) => d.accept());
  await btn("Batch regenerate…").click();
  await expect(panel).toContainText("Regenerate · done", { timeout: 15000 });
  expect(await voice()).toBe("bm_daniel");
  expect(await page.locator("audio").getAttribute("src")).toBeNull();
});
