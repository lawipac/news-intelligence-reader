import { test, expect } from "@playwright/test";
test("continuous local GPU playback, recovery and queue timing", async ({
  page,
}) => {
  test.setTimeout(300000);
  page.setDefaultTimeout(12000);
  page.on("pageerror", (err) => console.log("page error", err.message));
  const origin = "http://127.0.0.1:8082",
    headers = { origin, "x-reader": "1" };
  await page.route("**/*", (r) =>
    r
      .request()
      .url()
      .startsWith(origin + "/")
      ? r.continue()
      : r.abort(),
  );
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  await page.goto("/");
  await page.getByLabel("Owner password").fill("browser-fixture");
  await btn("Sign in").click();
  const api = page.request;
  const state = async () =>
    (await (await api.get("/api/entries")).json()).items.map(
      (i: { id: number; starred: boolean; status: string }) => [
        i.id,
        i.starred,
        i.status,
      ],
    );
  await expect(page.locator("article")).toHaveCount(30);
  const before = await state();
  await expect(page.locator("article")).toHaveCount(30);
  expect(
    (
      await api.put("/api/listening/session", {
        headers,
        data: { rows: [], current: null, position: 0, listened: 0 },
      })
    ).ok(),
  ).toBeTruthy();
  await page.reload();
  await btn("Audio settings").click();
  await page.getByLabel("Queue limit").fill("10");
  await page.getByLabel("Between articles").fill("1200");
  await page
    .getByRole("combobox", { name: /Playback speed/ })
    .selectOption("2");
  await btn("Save preferences").click();
  await expect(
    page.getByRole("dialog", { name: "Audio settings" }),
  ).not.toBeVisible();
  const media = page.locator("audio");
  const current = page.locator('article[data-playing="playing"]');
  let prepared = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/prepare")) console.log("preparing", ++prepared);
  });
  console.log("starting Play All");
  await btn("Play All").click();
  await expect(current).toHaveCount(1, { timeout: 15000 });
  await expect.poll(() => prepared).toBeGreaterThanOrEqual(1);
  console.log("pausing");
  await btn("Pause playback").click();
  await expect(page.locator('article[data-playing="paused"]')).toHaveCount(1);
  const source = await media.getAttribute("src");
  await page
    .locator("article")
    .first()
    .getByLabel("Regenerate narration without playing")
    .click();
  await expect(page.getByText("Narration regenerated.")).toBeVisible();
  expect(await media.getAttribute("src")).toBe(source);
  await btn("Next queued article").click();
  await expect(page.locator("article").nth(1)).toHaveAttribute(
    "data-playing",
    "playing",
  );
  await media.evaluate((a: HTMLAudioElement) => (a.currentTime = 2));
  console.log("pausing");
  await btn("Pause playback").click();
  await expect
    .poll(
      async () =>
        (await (await api.get("/api/listening/session")).json()).queue.position,
    )
    .toBeGreaterThanOrEqual(1.9);
  await page.reload();
  await expect(page.getByText("Resume listening?")).toBeVisible();
  expect(await media.getAttribute("src")).toBeNull();
  await page.getByRole("button", { name: /Resume listening/ }).click();
  await expect(current).toHaveCount(1);
  expect(
    await media.evaluate((a: HTMLAudioElement) => a.currentTime),
  ).toBeGreaterThan(1.8);
  console.log("recovery verified");
  await btn("Stop narration").click();
  await btn("Show listening queue").click();
  await btn("Clear queue").click();
  await media.evaluate((a: HTMLAudioElement) => {
    const m = {
      starts: [] as number[],
      ends: [] as number[],
      seconds: [] as number[],
    };
    a.addEventListener("playing", () => {
      m.starts.push(performance.now());
      m.seconds.push(a.duration);
    });
    a.addEventListener("ended", () => m.ends.push(performance.now()));
    Object.assign(window, { timing: m });
  });
  prepared = 0;
  console.log("starting Play All");
  await btn("Play All").click();
  for (let i = 0; i < 10; i++) {
    await expect(page.locator("article").nth(i)).toHaveAttribute(
      "data-playing",
      "playing",
      { timeout: 24000 },
    );
    console.log(
      "playing",
      i + 1,
      await media.evaluate((a: HTMLAudioElement) => [
        a.duration,
        a.playbackRate,
      ]),
    );
  }
  await expect(page.locator(".listen-message")).toContainText("10 played", {
    timeout: 24000,
  });
  const m = await page.evaluate(
    () =>
      (
        window as unknown as {
          timing: { starts: number[]; ends: number[]; seconds: number[] };
        }
      ).timing,
  );
  const gaps = m.ends
    .slice(0, -1)
    .map((end, i) => Math.round(m.starts[i + 1] - end));
  console.log(
    "articles",
    m.ends.length,
    "seconds",
    m.seconds.reduce((a, b) => a + b, 0),
    "gaps ms",
    gaps,
    "preparation requests",
    prepared,
  );
  expect(m.ends).toHaveLength(10);
  expect(prepared).toBe(9);
  expect(await state()).toEqual(before);
  await expect(current).toHaveCount(0);
  await btn("Close").click();
});
