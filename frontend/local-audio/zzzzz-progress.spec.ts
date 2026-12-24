import { test, expect } from "@playwright/test";

test("progress stays current without autoplay", async ({ page }) => {
  const origin = "http://127.0.0.1:8082";
  await page.route("**/*", (r) =>
    r
      .request()
      .url()
      .startsWith(origin + "/")
      ? r.continue()
      : r.abort(),
  );
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("article")).toHaveCount(30);
  await page.getByRole("button", { name: "Audio settings" }).click();
  await page.getByLabel("Queue limit").fill("500");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(
    page.getByRole("dialog", { name: "Audio settings" }),
  ).not.toBeVisible();
  await page.getByRole("button", { name: "Prepare", exact: true }).click();
  const panel = page.getByRole("dialog", { name: "Prepare audio" });
  await panel.getByRole("combobox").first().selectOption("all");
  await panel.evaluate((el) => {
    let last = -1;
    const samples: number[] = [];
    Object.assign(window, { progressSamples: samples });
    new MutationObserver(() => {
      const value =
        el.querySelector<HTMLProgressElement>('progress[max="40"]')?.value;
      if (value !== undefined && value !== last) {
        samples.push(performance.now());
        last = value;
      }
    }).observe(el, { attributes: true, childList: true, subtree: true });
  });
  page.once("dialog", (d) => d.accept());
  await panel.getByRole("button", { name: /Batch regenerate/ }).click();
  await expect(panel.locator("section").first()).toContainText(
    "40 generated · 0 cached · 0 failed",
    { timeout: 90000 },
  );
  await expect(panel.locator("section").first()).toContainText(
    "Regenerate · done",
  );
  const times = await page.evaluate(
    () => (window as unknown as { progressSamples: number[] }).progressSamples,
  );
  const intervals = times.slice(1).map((t, i) => t - times[i]);
  console.log("Progress intervals ms", intervals);
  expect(intervals.length).toBeGreaterThan(1);
  expect(Math.max(...intervals)).toBeLessThanOrEqual(1500);
  expect(await page.locator("audio").getAttribute("src")).toBeNull();
});
