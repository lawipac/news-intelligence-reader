import { test, expect } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:8086" });
test("bilingual queue keeps one article, switches language and restores position", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const mode = page.getByLabel("Listening mode", { exact: true });
  await expect(mode).toBeVisible();
  if (await page.getByText("Discard", { exact: true }).isVisible())
    await page.getByText("Discard", { exact: true }).click();
  await mode.selectOption("en-zh");
  await expect(mode).toHaveAttribute("title", "Listening mode: English → 中文");
  await expect(page.locator(".mode-picker svg")).toHaveCount(2);
  await page.locator("article .voice-action").first().click();
  const lang = page.locator(".language-tag");
  await expect(lang).toHaveText("EN");
  await expect(page.locator("article[data-playing=playing]")).toHaveCount(1);
  await page.keyboard.press("Alt+j");
  await expect(lang).toHaveText("中文");
  await expect(page.locator("article[data-playing=playing]")).toHaveCount(1);
  await page.getByRole("button", { name: "Pause playback" }).click();
  await expect(page.locator("article[data-playing=paused]")).toHaveCount(1);
  await page.waitForTimeout(250);
  await page.reload();
  await page.getByText(/Resume listening ·/).click();
  await expect(lang).toHaveText("中文");
  await page.keyboard.press("Alt+k");
  await expect(lang).toHaveText("EN");
  await page.keyboard.press("Shift+x");
  await expect(lang).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 800 });
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    )
    .toBe(true);
});
test("language gap pauses, mode changes finish the playing track and strict mode blocks missing tracks", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  const mode = page.getByLabel("Listening mode", { exact: true });
  await expect(mode).toBeVisible();
  if (await page.getByText("Discard", { exact: true }).isVisible())
    await page.getByText("Discard", { exact: true }).click();
  await page.getByTitle("Simplified Chinese", { exact: true }).click();
  await expect(mode).toHaveValue("zh");
  await page.getByTitle("English", { exact: true }).click();
  await expect(mode).toHaveValue("en");
  await page.keyboard.press("b");
  await expect(mode).toHaveValue("en-zh");
  for (const [value, title] of [
    ["zh", "Simplified Chinese"],
    ["en-zh", "Bilingual"],
    ["en", "English"],
    ["zh-en", "Bilingual"],
  ]) {
    await mode.selectOption(value);
    await expect(page.getByTitle(title, { exact: true })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expect(mode).toHaveValue(value);
  }
  await page.getByTitle("Bilingual", { exact: true }).click();
  await expect(mode).toHaveValue("en-zh");
  await mode.selectOption("zh-en");
  await page.keyboard.press("Shift+x");
  const label = page.locator(".language-tag");
  const article = page.locator("article").first();
  const audio = page.locator("audio[aria-label='Article narration']");
  const end = () =>
    audio.evaluate((el: HTMLAudioElement) => {
      el.currentTime = el.duration - 0.1;
    });
  await article.locator(".voice-action").click();
  await expect(article).toHaveAttribute("data-playing", "playing");
  await expect(label).toHaveText("中文");
  await expect(mode).toHaveValue("zh-en");
  await end();
  await expect(article).toHaveAttribute("data-playing", "between");
  await article.locator("h2 button").focus();
  await page.keyboard.press("Space");
  await expect(article).toHaveAttribute("data-playing", "paused");
  await page.waitForTimeout(900);
  await expect(article).toHaveAttribute("data-playing", "paused");
  await page.keyboard.press("Space");
  await expect(article).toHaveAttribute("data-playing", "playing");
  await expect(label).toHaveText("EN");
  await page.getByTitle("English", { exact: true }).click();
  await expect(mode).toHaveValue("en");
  await expect(article).toHaveAttribute("data-playing", "playing");
  await end();
  await expect(
    page.getByRole("button", { name: "Replay", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Audio settings", exact: true })
    .click();
  await page.getByLabel("Require both languages").check();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await mode.selectOption("zh-en");
  await page.route("**/api/mandarin/*/play", (r) =>
    r.fulfill({ status: 503, json: { detail: "Mandarin offline" } }),
  );
  await article.locator(".voice-action").click();
  await expect(page.getByLabel("Retry narration")).toBeVisible();
  await page.unroute("**/api/mandarin/*/play");
  await page.getByLabel("Retry narration").click();
  await expect(article).toHaveAttribute("data-playing", "playing");
  await page.keyboard.press("Shift+x");
});

test("language rebuilds the queue in place and closing clears the saved queue", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  await button("Sign in").click();
  const mode = page.getByLabel("Listening mode", { exact: true });
  await expect(mode).toBeVisible();
  await page.keyboard.press("Shift+x");
  await mode.selectOption("zh");
  const bar = page.locator(".listen-bar");
  await expect(bar).toContainText(
    /1 \/ [2-9]\d* · stopped|1 \/ 1\d+ · stopped/,
  );
  await expect(page.locator("article[data-playing]")).toHaveCount(0);
  await button("Next queued article").click();
  const second = page.locator("article").nth(1);
  await expect(second).toHaveAttribute("data-playing", "playing");
  const title = await bar.locator("strong").innerText();
  await mode.selectOption("en-zh");
  await expect(bar.locator(".language-tag")).toHaveText("EN");
  await expect(second).toHaveAttribute("data-playing", "playing");
  await button("Pause playback").click();
  await expect(second).toHaveAttribute("data-playing", "paused");
  await mode.selectOption("zh-en");
  await expect(bar.locator(".language-tag")).toHaveText("中文");
  await expect(second).toHaveAttribute("data-playing", "paused");
  await button("Resume playback").click();
  await expect(second).toHaveAttribute("data-playing", "playing");
  await button("Stop narration").click();
  await mode.selectOption("en");
  await expect(bar).toContainText("stopped");
  await expect(bar.locator(".language-tag")).toHaveText("EN");
  await expect(bar.locator("strong")).toHaveText(title);
  await expect(bar).toContainText("2 /");
  await button("Resume playback").click();
  await expect(second).toHaveAttribute("data-playing", "playing");
  const cleared = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/listening/session") &&
      r.request().method() === "PUT" &&
      r.request().postDataJSON().rows.length === 0,
  );
  await button("Close audio bar and clear queue").click();
  await expect(bar).toHaveCount(0);
  await expect(page.locator("article[data-playing]")).toHaveCount(0);
  expect((await cleared).ok()).toBeTruthy();
  await page.reload();
  await expect(mode).toBeVisible();
  await expect(bar).toHaveCount(0);
  expect(
    (await (await page.request.get("/api/listening/session")).json()).queue,
  ).toBeNull();
  await page.getByTitle("Simplified Chinese", { exact: true }).click();
  await expect(bar).toContainText("1 /");
  await expect(bar.locator(".language-tag")).toHaveText("中文");
  await page.keyboard.press("Shift+x");
});
