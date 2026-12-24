import { test, expect } from "@playwright/test";
test("measure cached controls with synthetic local speech", async ({
  page,
}) => {
  page.setDefaultTimeout(12000);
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
  const first = page.locator("article").first(),
    audio = page.locator("audio");
  await expect(first).toBeVisible();
  await first.getByLabel("Regenerate narration without playing").click();
  await expect(page.locator(".listen-message")).toContainText(
    "Narration regenerated.",
  );
  const headers = { origin, "x-reader": "1" };
  const rows = (await (await page.request.get("/api/entries")).json()).items;
  const trials = 20;
  const idle: number[][] = [],
    loaded: number[][] = [];
  for (let i = 0; i < trials * 2; i++) {
    if (i >= trials) {
      const ids = rows.slice(12, 29).map((r: { id: number }) => r.id);
      const started = await page.request.post("/api/preparation", {
        headers,
        data: { ids, force: true, confirmed: ids.length },
      });
      expect(started.ok()).toBeTruthy();
      await expect
        .poll(
          async () =>
            (await (await page.request.get("/api/preparation")).json())
              .batches[0].ready,
        )
        .toBeGreaterThan(0);
    }
    const measured: number[] = [];
    for (const [event, locator] of [
      ["playing", first.locator(".voice-action")],
      ["pause", page.getByRole("button", { name: "Pause playback" })],
      ["playing", page.getByRole("button", { name: "Resume playback" })],
    ] as const) {
      await page.evaluate((event) => {
        const a = document.querySelector("audio")!;
        delete a.dataset.elapsed;
        document.addEventListener(
          "click",
          () => {
            const t = performance.now();
            a.addEventListener(
              event,
              () =>
                (a.dataset.elapsed = String(Math.round(performance.now() - t))),
              { once: true },
            );
          },
          { capture: true, once: true },
        );
      }, event);
      await locator.click();
      await expect(audio).toHaveAttribute("data-elapsed", /^[0-9]+$/);
      measured.push(Number(await audio.getAttribute("data-elapsed")));
    }
    (i >= trials ? loaded : idle).push(measured);
    if (i >= trials) {
      const b = (await (await page.request.get("/api/preparation")).json())
        .batches[0];
      expect(b.state).toBe("running");
      expect(
        (
          await page.request.post("/api/preparation/" + b.id + "/cancel", {
            headers,
          })
        ).ok(),
      ).toBeTruthy();
    }
    expect(await audio.evaluate((a: HTMLAudioElement) => a.paused)).toBeFalsy();
    await page.getByRole("button", { name: "Stop narration" }).click();
  }
  for (const [name, results] of [
    ["idle", idle],
    ["loaded", loaded],
  ] as const) {
    for (const [i, action] of ["play", "pause", "resume"].entries()) {
      const values = results.map((row) => row[i]).sort((a, b) => a - b);
      console.log(
        name,
        action,
        "ms",
        JSON.stringify({
          count: values.length,
          median: (values[9] + values[10]) / 2,
          p95: values[18],
          max: values[19],
        }),
      );
    }
  }
});
