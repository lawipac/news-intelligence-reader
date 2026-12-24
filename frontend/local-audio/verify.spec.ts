import { test, expect } from "@playwright/test";
test("Kokoro sample playback and cache", async ({ page }) => {
  const origin = "http://127.0.0.1:8082",
    headers = { origin, "x-reader": "1" },
    api = page.request;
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
  const panel = page.getByRole("dialog", { name: "Audio settings" });
  await expect(panel).toContainText("28 voices");
  await expect(panel).toContainText("0 files");
  await panel.getByRole("button", { name: "Save preferences" }).click();
  await expect(panel).not.toBeVisible();
  const item = page.locator("article").first(),
    media = page.locator("audio");
  const entries = async () =>
    (await (await api.get("/api/entries")).json()).items;
  const detail = await (await api.get("/api/entries/49")).json();
  expect(detail.excerpt).toContain("Fishing boats");
  expect(detail.excerpt).toMatch(/[\u4e00-\u9fff]/);
  const before = await entries();
  expect(before[0].id).toBe(49);
  const url = "/api/entries/" + before[0].id + "/audio";
  async function finish(job: {
    state: string;
    id: string;
    clip: string;
    ms: number;
    hit: boolean;
  }) {
    while (["queued", "generating"].includes(job.state)) {
      await new Promise((r) => setTimeout(r, 20));
      job = await (await api.get("/api/audio/jobs/" + job.id)).json();
    }
    expect(job.state).toBe("ready");
    console.log("worker ms", job.ms, "hit", job.hit);
    return job;
  }
  const first = page.waitForResponse((r) => r.url().endsWith(url));
  await item.locator(".voice-action").click();
  const generated = await finish(await (await first).json());
  await expect
    .poll(() => media.evaluate((el: HTMLAudioElement) => el.duration), {
      timeout: 15000,
    })
    .toBeGreaterThan(1);
  if (await media.evaluate((el: HTMLAudioElement) => el.paused))
    await media.evaluate((el: HTMLAudioElement) => el.play());
  await expect
    .poll(() => media.evaluate((el: HTMLAudioElement) => el.currentTime))
    .toBeGreaterThan(0);
  const headline = item.locator("h2 button");
  await headline.focus();
  for (const paused of [true, false, true]) {
    await page.keyboard.press("Space");
    await expect
      .poll(() => media.evaluate((el: HTMLAudioElement) => el.paused))
      .toBe(paused);
    await expect(page.locator("dialog[open]")).toHaveCount(0);
  }
  const original = await media.getAttribute("src");
  const regen = page.waitForResponse((r) =>
    r.url().endsWith(url + "/regenerate"),
  );
  await item.getByLabel("Regenerate narration without playing").click();
  const fresh = await finish(await (await regen).json());
  expect(fresh.clip).not.toBe(generated.clip);
  await expect(page.getByText("Narration regenerated.")).toBeVisible();
  expect(await media.getAttribute("src")).toBe(original);
  expect(
    await media.evaluate((el: HTMLAudioElement) => el.paused),
  ).toBeTruthy();
  await page.getByLabel("Stop narration").click();
  for (let i = 0; i < 3; i++) {
    const start = Date.now();
    const hit = await finish(await (await api.post(url, { headers })).json());
    expect(hit.hit).toBeTruthy();
    expect(hit.clip).toBe(fresh.clip);
    const r = await api.get("/api/audio/" + hit.clip);
    const data = await r.body();
    expect(data.subarray(0, 4).toString()).toBe("RIFF");
    console.log(
      "cached request through WAV delivery ms",
      Date.now() - start,
      "bytes",
      data.length,
    );
  }
  const batch = Date.now();
  const response = await api.post("/api/audio/status", {
    headers,
    data: { ids: before.map((i: { id: number }) => i.id) },
  });
  expect((await response.json())[before[0].id]).toBe("cached");
  console.log("30 statuses ms", Date.now() - batch);
  const state = (items: { id: number; status: string; starred: boolean }[]) =>
    items.map((i) => [i.id, i.status, i.starred]);
  expect(state(await entries())).toEqual(state(before));
});
