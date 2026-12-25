import { test, expect } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:8081" });
test("translation display and generation history", async ({ page }) => {
  page.setDefaultTimeout(5000);
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const first = page.locator("article").first();
  await first.locator("h2 button").focus();
  await page.keyboard.press("b");
  await expect(first.locator(".zh-head")).toHaveText("测试标题");
  await page.keyboard.press("Shift+t");
  const panel = page.locator(".translation-panel");
  await expect(panel).toBeVisible();
  await panel.locator("select").selectOption("HY-MT1.5-7B");
  page.on("dialog", (d) => d.accept());
  await panel.getByText("Regenerate translation").click();
  await expect(panel.locator("section")).toHaveCount(2);
  await panel.getByText("Restore").click();
  await expect(panel.getByText(/Active · Qwen/)).toBeVisible();
  await panel.getByText("Close", { exact: true }).click();
  await page.keyboard.press("Alt+t");
  await panel.getByText("Prepare missing", { exact: true }).click();
  await expect(panel.locator("progress")).toBeVisible();
  await panel.getByText("Pause", { exact: true }).click();
  await panel.getByText("Resume", { exact: true }).click();
  await panel.getByText("Cancel pending").click();
  await panel.getByText("Close", { exact: true }).click();
  await page.reload();
  await expect(first.locator(".zh-head")).toHaveText("测试标题");
  await page.setViewportSize({ width: 375, height: 800 });
  await page.getByRole("button", { name: "中文", exact: true }).click();
  await expect(first.locator("h2")).toHaveText("测试标题");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.getByRole("button", { name: "EN", exact: true }).click();
});
