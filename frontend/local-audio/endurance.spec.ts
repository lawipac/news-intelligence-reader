import { test, expect } from "@playwright/test";

// Opt in separately. Never shorten this by seeking or increasing playback rate.
test("one hour of English narration in Firefox", async ({ page }) => {
  test.setTimeout(80 * 60 * 1000);
  const origin = "http://127.0.0.1:8082";
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.name));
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
  await btn("Sign in").click();
  await expect(page.locator("article")).toHaveCount(30);
  const state = async () =>
    await (await page.request.get("/api/counts")).json();
  const before = await state();
  const audio = page.locator("audio");
  await audio.evaluate((a: HTMLAudioElement) => {
    const m = {
      start: 0,
      ends: 0,
      seconds: 0,
      lastEnd: 0,
      gaps: [] as number[],
      ids: [] as number[],
      clips: [] as string[],
      faults: [] as string[],
      visible: 0,
    };
    Object.assign(window, { runStats: m });
    a.addEventListener("error", () => m.faults.push("media error"));
    a.addEventListener("playing", () => {
      const now = performance.now();
      if (!m.start) m.start = now;
      if (m.lastEnd) m.gaps.push(now - m.lastEnd);
      if (
        m.ids.length !== m.ends ||
        a.playbackRate !== 1 ||
        document.querySelectorAll("audio").length !== 1
      )
        m.faults.push("unexpected start");
      const id = Number(
        document
          .querySelector("article[data-playing]")
          ?.getAttribute("data-track"),
      );
      m.ids.push(id);
      m.clips.push(a.currentSrc);
      const index = m.ids.length - 1;
      setTimeout(() => {
        const row = document.querySelector('article[data-playing="playing"]');
        const bar = document.querySelector(".listen-bar");
        const rect = row?.getBoundingClientRect();
        m.ids[index] = Number(row?.getAttribute("data-track"));
        if (
          rect &&
          bar &&
          rect.top >= -1 &&
          rect.bottom <= bar.getBoundingClientRect().top + 1
        )
          m.visible++;
      }, 1800);
    });
    a.addEventListener("ended", () => {
      m.ends++;
      m.seconds += a.duration;
      m.lastEnd = performance.now();
    });
  });
  const stats = () =>
    page.evaluate(() => {
      const m = (
        window as unknown as {
          runStats: {
            start: number;
            ends: number;
            seconds: number;
            gaps: number[];
            ids: number[];
            clips: string[];
            faults: string[];
            visible: number;
          };
        }
      ).runStats;
      const gaps = [...m.gaps].sort((a, b) => a - b);
      return {
        elapsed: m.start ? (performance.now() - m.start) / 1000 : 0,
        seconds: m.seconds,
        ends: m.ends,
        starts: m.ids.length,
        unique: new Set(m.clips).size,
        order: m.ids.slice(0, m.ends).every((id, i) => id === i + 1),
        faults: m.faults,
        visible: m.visible,
        median: gaps[Math.floor(gaps.length * 0.5)],
        p95: gaps[Math.ceil(gaps.length * 0.95) - 1],
        max: gaps.at(-1),
      };
    });
  await btn("Play All").click();
  await expect(page.locator('[data-playing="playing"]')).toHaveCount(1, {
    timeout: 60000,
  });
  let reported = -1,
    progress = Date.now(),
    last = 0;
  while (true) {
    await page.waitForTimeout(5000);
    const s = await stats();
    if (s.ends > last) {
      last = s.ends;
      progress = Date.now();
    }
    if (Math.floor(s.elapsed / 300) > reported || s.seconds >= 3600) {
      reported = Math.floor(s.elapsed / 300);
      console.log("progress", JSON.stringify(s));
      console.log(
        "diagnostics",
        JSON.stringify(
          await (await page.request.get("/api/audio/diagnostics")).json(),
        ),
      );
    }
    expect(Date.now() - progress).toBeLessThan(90000);
    if (s.elapsed >= 3600 && s.seconds >= 3600) break;
  }
  await btn("Stop narration").click();
  const s = await stats();
  console.log("final", JSON.stringify(s));
  expect(s.order).toBeTruthy();
  expect(s.unique).toBe(s.starts);
  expect(s.faults).toEqual([]);
  expect(errors).toEqual([]);
  expect(s.visible).toBeGreaterThanOrEqual(s.ends);
  expect(await state()).toEqual(before);
  await expect(audio).not.toHaveAttribute("src", /.+/);
});
