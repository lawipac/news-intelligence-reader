import { test, expect } from "@playwright/test";

// Separate latency probe. Seeking here never contributes to endurance time.
test("transition latency with 270 mounted headlines", async ({ page }) => {
  test.setTimeout(240000);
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
  await expect(page.locator("article")).toHaveCount(30);
  expect(
    (
      await page.request.put("/api/listening/session", {
        headers,
        data: { rows: [], current: null, position: 0, listened: 0 },
      })
    ).ok(),
  ).toBeTruthy();
  await page.reload();
  for (let count = 30; count < 270; count += 30) {
    await expect(page.locator("article")).toHaveCount(count);
    await btn("Load more").click();
  }
  await expect(page.locator("article")).toHaveCount(270);
  const ids = Array.from({ length: 56 }, (_, i) => i + 1);
  const res = await page.request.post("/api/preparation", {
    headers,
    data: { ids },
  });
  expect(res.ok()).toBeTruthy();
  const { id } = await res.json();
  await expect
    .poll(
      async () => {
        const batches = (
          await (await page.request.get("/api/preparation")).json()
        ).batches;
        return batches.find((b: { id: string }) => b.id === id)?.state;
      },
      { timeout: 60000 },
    )
    .toBe("done");
  const media = page.locator("audio");
  await media.evaluate((a: HTMLAudioElement) => {
    const gaps: number[] = [];
    Object.assign(window, { gaps });
    let end = 0;
    a.addEventListener("ended", () => (end = performance.now()));
    a.addEventListener("playing", () => {
      if (end) gaps.push(Math.round(performance.now() - end - 1200));
      end = 0;
    });
  });
  await btn("Play All").click();
  for (let i = 0; i < 50; i++) {
    await expect(page.locator("article").nth(i)).toHaveAttribute(
      "data-playing",
      "playing",
    );
    await media.evaluate(
      (a: HTMLAudioElement) => (a.currentTime = a.duration - 0.4),
    );
  }
  await expect(page.locator("article").nth(50)).toHaveAttribute(
    "data-playing",
    "playing",
  );
  await btn("Stop narration").click();
  const gaps = await page.evaluate(
    () => (window as unknown as { gaps: number[] }).gaps,
  );
  expect(gaps).toHaveLength(50);
  gaps.sort((a, b) => a - b);
  console.log(
    "270 headlines, 50 transitions, overhead ms",
    JSON.stringify({
      median: (gaps[24] + gaps[25]) / 2,
      p95: gaps[47],
      max: gaps[49],
    }),
  );
});
