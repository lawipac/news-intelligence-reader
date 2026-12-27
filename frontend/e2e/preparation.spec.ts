import { test, expect } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:8086" });
test("bilingual preparation keeps playback idle, controls batches and saves scheduling", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const play = page.locator("article .voice-action");
  await play.first().focus();
  await page.locator(".prep-hint").waitFor();
  const before = await play.nth(1).boundingBox();
  await play.nth(1).focus();
  await page.locator("article").nth(1).locator(".prep-hint").waitFor();
  expect((await play.nth(1).boundingBox())?.y).toEqual(before?.y);
  await page.getByRole("button", { name: "Prepare", exact: true }).click();
  const d = page.getByRole("dialog", { name: "Prepare audio" });
  const click = async (name: string) =>
    d.getByRole("button", { name, exact: true }).click();
  await expect(
    d.getByRole("combobox", { name: "Profile", exact: true }),
  ).toHaveValue("bilingual");
  await d
    .getByRole("combobox", { name: "Articles", exact: true })
    .selectOption("selected");
  // Earlier playback tests can prefetch the first few articles on this fixture server.
  await d.locator(".choices input").nth(1).uncheck();
  await d.locator(".choices input").nth(12).check();
  await expect(d.locator(".readiness")).toContainText("of 1 prepared");
  await expect(d.getByText(/Inspect unavailable articles/)).toBeVisible();
  await page.route("**/api/voice-review", (route) =>
    route.fulfill({ json: [{ group: "Technology", text: "测试AI设备。" }] }),
  );
  await click("System status");
  await d.getByText(/Pronunciation review/).click();
  await click("Add exception");
  await d.getByLabel("Phrase", { exact: true }).fill("AI");
  await d.getByLabel("Say as", { exact: true }).fill("人工智能");
  await click("Save preview rules");
  await click("Good");
  await expect(d.getByText(/Pronunciation review/)).toContainText("1 / 1");
  await d.getByText(/Pronunciation review/).click();
  await expect(
    d.getByText(/Synthetic library · Miniflux disconnected/),
  ).toBeVisible();
  await expect(d.locator(".studio")).toHaveCount(3);
  await expect(d.locator(".studio").first()).toContainText("Available");
  const download = page.waitForEvent("download");
  await click("Export diagnostics");
  expect((await download).suggestedFilename()).toBe("reader-status.json");
  await click("Overview");
  await click("Prepare missing");
  await expect(d).toContainText("Prepare · done");
  await expect(d).toContainText("Mandarin audio · 1 / 1");
  await click("Overview");
  await expect(d.locator(".readiness")).toContainText("1 of 1 prepared");
  await d
    .getByRole("combobox", { name: "Replace", exact: true })
    .selectOption("mandarin");
  page.once("dialog", (v) => v.accept());
  await click("Batch regenerate…");
  await expect(d).toContainText("Regenerate · done");
  await click("Schedule");
  await d.getByLabel("Enable scheduled preparation").check();
  await d.getByLabel("Per cycle").fill("1");
  await click("Save schedule");
  await expect(d.getByText(/Next check/)).toBeVisible();
  await click("Run now");
  await expect(d).toContainText("selected");
  await d.getByLabel("Enable scheduled preparation").uncheck();
  await click("Save schedule");
  await expect(d.getByText(/Next check/)).toHaveCount(0);
  await page.setViewportSize({ width: 375, height: 740 });
  await click("Overview");
  await expect
    .poll(() => d.evaluate((e) => e.scrollWidth <= e.clientWidth + 1))
    .toBe(true);
  await expect(page.locator("audio").first()).not.toHaveAttribute("src", /.+/);
});
