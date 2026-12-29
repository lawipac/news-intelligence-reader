import { test, expect, type Page } from "@playwright/test";
test.use({ baseURL: "http://127.0.0.1:5173" });
async function setup(page: Page) {
  await page.route("**/*", (r) =>
    r.request().url().startsWith("http://127.0.0.1:5173/")
      ? r.continue()
      : r.abort(),
  );
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("article")).toHaveCount(30);
  if (await page.getByText("Discard", { exact: true }).isVisible())
    await page.getByText("Discard", { exact: true }).click();
}
const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
test("queue follows playback, supports recovery and stays stable", async ({
  page,
}) => {
  await setup(page);
  await button(page, "Audio settings").click();
  await page.getByText("Audio diagnostics", { exact: true }).click();
  await expect(page.getByText(/Reader API v2/)).toBeVisible();
  await expect(page.getByText(/Free disk/)).toBeVisible();
  await button(page, "Close audio settings").click();
  const first = page.locator("article").first();
  const prepares: string[] = [];
  page.on("request", (r) => {
    if (r.url().endsWith("/prepare")) prepares.push(r.url());
  });
  await button(page, "Play All").click();
  await expect(first).toHaveAttribute("data-playing", "playing");
  await expect.poll(() => prepares.length).toBe(5);
  await first.locator("h2 button").focus();
  await page.keyboard.press("Space");
  await expect(first).toHaveAttribute("data-playing", "paused");
  await button(page, "All articles").click();
  await expect(page.locator(".voice-info")).toContainText("1 / 40");
  await button(page, "Refresh").click();
  await expect(page.locator(".voice-info")).toContainText("1 / 40");
  await page
    .getByRole("button", { name: /^Unread/ })
    .first()
    .click();
  await page.keyboard.press("q");
  await expect(page.locator(".listen-drawer li")).toHaveCount(40);
  await button(page, "Remove article 4").click();
  await expect(page.locator(".listen-drawer li")).toHaveCount(39);
  await button(page, "Close queue").click();
  await page.keyboard.press("Shift+j");
  await expect(page.locator("article").nth(1)).toHaveAttribute(
    "data-playing",
    "playing",
  );
  await button(page, "Pause playback").click();
  await page.keyboard.press("ArrowRight");
  await expect
    .poll(() =>
      page.locator("audio").evaluate((a: HTMLAudioElement) => a.currentTime),
    )
    .toBeGreaterThan(4);
  await button(page, "Play All").click();
  await button(page, "Append articles").click();
  await expect(page.locator(".voice-info")).toContainText("2 / 40");
  await expect
    .poll(
      async () =>
        (await (await page.request.get("/api/listening/session")).json()).queue
          .position,
    )
    .toBeGreaterThan(4);
  await page.reload();
  await expect(page.getByText("Resume listening?")).toBeVisible();
  expect(await page.locator("audio").getAttribute("src")).toBeNull();
  await page.getByRole("button", { name: /Resume listening/ }).click();
  await expect(page.locator("article").nth(1)).toHaveAttribute(
    "data-playing",
    "playing",
  );
  await button(page, "Previous queued article").click();
  await expect(first).toHaveAttribute("data-playing", "playing");
  await button(page, "Show listening queue").click();
  const target = (
    await (await page.request.get("/api/listening/session")).json()
  ).queue.rows[36].id;
  await page.locator(".listen-drawer .jump").nth(36).click();
  await button(page, "Close queue").click();
  await button(page, "Locate playing article").click();
  await expect(
    page.locator("article[data-track='" + target + "']"),
  ).toHaveAttribute("data-playing", "playing");
  await page.keyboard.press("x");
  await expect(page.locator("audio")).toHaveAttribute("src", /.+/);
  await page.keyboard.press("Shift+x");
  await expect(page.locator("audio")).not.toHaveAttribute("src", /.+/);
  await expect
    .poll(
      async () =>
        (await (await page.request.get("/api/listening/session")).json()).queue,
    )
    .toBeNull();
  await expect(page.locator(".listen-bar")).toHaveCount(0);
});
test("late audio does not restart after stop", async ({ page }) => {
  await setup(page);
  await test.step("prepare selected samples without playback and confirm replacements", async () => {
    await button(page, "Prepare").click();
    const panel = page.getByRole("dialog", { name: "Prepare audio" });
    await panel.getByRole("combobox").first().selectOption("selected");
    await panel.locator(".choices input").first().check();
    await button(page, "Prepare missing").click();
    await expect(panel).toContainText("Prepare · done");
    const previous = await panel.locator("section").count();
    page.once("dialog", (d) => d.dismiss());
    await button(page, "Batch regenerate…").click();
    await expect(panel.locator("section")).toHaveCount(previous);
    page.once("dialog", (d) => d.accept());
    await button(page, "Batch regenerate…").click();
    await expect(panel).toContainText("Regenerate · done");
    expect(await page.locator("audio").getAttribute("src")).toBeNull();
    await button(page, "Close").click();
  });
  let release!: () => void;
  const hold = new Promise<void>((r) => (release = r));
  await page.route("**/entries/*/audio", async (route) => {
    const response = await route.fetch();
    await hold;
    await route.fulfill({ response });
  });
  await page.locator(".voice-action").first().click();
  await button(page, "Stop narration").click();
  release();
  await page.waitForTimeout(350);
  expect(await page.locator("audio").getAttribute("src")).toBeNull();
  await page.setViewportSize({ width: 360, height: 800 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
  await button(page, "Show listening queue").click();
  await button(page, "Clear queue").click();
});
test("two articles finish without looping", async ({ page }) => {
  await setup(page);
  // A two-item batch can now refill. Exercise a genuinely exhausted snapshot.
  await page.route("**/api/listening/snapshot?*", async (route) => {
    const response = await route.fetch();
    const snapshot = await response.json();
    expect(snapshot.rows).toHaveLength(2);
    await route.fulfill({
      response,
      json: { ...snapshot, total: 2, partial: false },
    });
  });
  await button(page, "Audio settings").click();
  await page.getByLabel("Queue limit").fill("2");
  await page.getByLabel("Between articles").fill("100");
  await button(page, "Save preferences").click();
  await expect(
    page.getByRole("dialog", { name: "Audio settings" }),
  ).not.toBeVisible();
  await page.locator("article h2 button").first().focus();
  await page.keyboard.press("Shift+Space");
  for (let i = 0; i < 2; i++) {
    await expect(page.locator("article").nth(i)).toHaveAttribute(
      "data-playing",
      "playing",
    );
    await page
      .locator("audio")
      .evaluate((a: HTMLAudioElement) => (a.currentTime = a.duration - 0.15));
  }
  await expect(page.locator(".listen-message")).toContainText("2 played");
  await expect(page.locator("article[data-playing]")).toHaveCount(0);
  await button(page, "Close").click();
});

test("three consecutive synthesis failures pause and retry", async ({
  page,
}) => {
  await setup(page);
  await button(page, "Audio settings").click();
  await page.getByLabel("Queue limit").fill("6");
  await page.getByLabel("Between articles").fill("0");
  await button(page, "Save preferences").click();
  await expect(
    page.getByRole("dialog", { name: "Audio settings" }),
  ).not.toBeVisible();
  let calls = 0;
  await page.route("**/entries/*/audio", async (route) => {
    if (++calls <= 3)
      return route.fulfill({
        json: {
          state: "failed",
          error: "Synthetic failure",
          unavailable: false,
        },
      });
    return route.continue();
  });
  await button(page, "Play All").click();
  await expect(button(page, "Retry narration")).toBeVisible();
  expect(calls).toBe(3);
  await button(page, "Retry narration").click();
  await expect(page.locator("article").nth(2)).toHaveAttribute(
    "data-playing",
    "playing",
  );
  await button(page, "Show listening queue").click();
  await button(page, "Clear queue").click();
});
test("second tab pauses the first and expired sessions stop playback", async ({
  page,
}) => {
  await setup(page);
  await button(page, "Play All").click();
  await expect(page.locator("article").first()).toHaveAttribute(
    "data-playing",
    "playing",
  );
  const other = await page.context().newPage();
  await other.goto("/");
  await other.locator(".voice-action").nth(1).click();
  await expect(other.locator("article").nth(1)).toHaveAttribute(
    "data-playing",
    "playing",
  );
  await expect(page.locator("article").first()).toHaveAttribute(
    "data-playing",
    "paused",
  );
  await other.route("**/api/listening/session", (route) =>
    route.fulfill({ status: 401, json: { detail: "Sign in required" } }),
  );
  await other.locator("audio").evaluate((a: HTMLAudioElement) => a.pause());
  await expect(other.getByLabel("Owner password")).toBeVisible();
  await expect(other.locator("audio")).toHaveCount(0);
});

test("follow keeps articles above the player on desktop and mobile", async ({
  page,
}) => {
  await setup(page);
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 640 });
    await button(page, "Audio settings").click();
    await page.getByLabel("Queue limit").fill("5");
    await page.getByLabel("Between articles").fill("50");
    await button(page, "Save preferences").click();
    await expect(
      page.getByRole("dialog", { name: "Audio settings" }),
    ).not.toBeVisible();
    await button(page, "Play All").click();
    for (let i = 0; i < 5; i++) {
      const row = page.locator("article").nth(i);
      await expect(row).toHaveAttribute("data-playing", "playing");
      await expect
        .poll(() =>
          row.evaluate((el) => {
            const bounds = el.getBoundingClientRect();
            const bar = document
              .querySelector(".listen-bar")!
              .getBoundingClientRect();
            return bounds.top >= 0 && bounds.bottom <= bar.top;
          }),
        )
        .toBe(true);
      if (i === 0) await page.mouse.wheel(0, 160);
      if (i < 4)
        await page
          .locator("audio")
          .evaluate(
            (a: HTMLAudioElement) => (a.currentTime = a.duration - 0.15),
          );
    }
    await button(page, "Show listening queue").click();
    await button(page, "Clear queue").click();
  }
});
