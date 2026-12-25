// Run against sample_translation.py --endurance only.
const { firefox } = require("playwright"),
  assert = require("node:assert/strict");
const origin = "http://127.0.0.1:8082";
(async () => {
  const browser = await firefox.launch({ headless: true });
  try {
    const p = await browser.newPage({ viewport: { width: 1366, height: 850 } });
    p.setDefaultTimeout(12000);
    const log = (...args) => console.log(new Date().toISOString(), ...args);
    await p.route("**/*", (r) =>
      r
        .request()
        .url()
        .startsWith(origin + "/")
        ? r.continue()
        : r.abort(),
    );
    const faults = [];
    p.on("pageerror", (e) => {
      faults.push(e.message);
      log("error", e.message);
    });
    p.on("dialog", (d) => d.accept());
    let starts = 0,
      ends = 0,
      mediaErrors = 0,
      translated = 0,
      bad = 0;
    p.on("response", (r) => {
      if (
        r.request().method() === "POST" &&
        /translation\/\d+$/.test(r.url())
      ) {
        if (r.ok()) translated++;
        else {
          bad++;
          log("translation rejected", r.status());
        }
      }
    });
    await p.exposeFunction("recordEvent", (e) => {
      if (e === "playing") starts++;
      if (e === "ended") ends++;
      if (e === "error") mediaErrors++;
    });
    await p.addInitScript(() => {
      for (const event of ["playing", "ended", "error"])
        document.addEventListener(
          event,
          (e) => {
            if (e.target.tagName === "AUDIO") window.recordEvent(event);
          },
          true,
        );
    });
    async function api(path, data, method = "POST") {
      const r = await p.request.fetch(origin + "/api/" + path, {
        method: data ? method : "GET",
        headers: { origin, "x-reader": "1" },
        data,
        timeout: 40000,
      });
      if (!r.ok()) throw Error(path + " " + r.status());
      return r.json();
    }
    const btn = (name) => p.getByRole("button", { name, exact: true });
    await p.goto(origin);
    await p.getByLabel("Owner password").fill("browser-fixture");
    await btn("Sign in").click();
    await p.locator("article").first().waitFor();
    const session = await api("auth/session");
    assert(session.source === "sample" && session.translation && session.audio);
    const all = async () => (await api("entries?view=all&limit=100")).items;
    const items = await all();
    const baseline = (list) => list.map((i) => [i.id, i.status, i.starred]);
    const ids = items.map((x) => x.id);
    const state = async () => api("translation/status", { ids });
    const initial = await state();
    const job = async (id, model = "Qwen3-8B") =>
      api("translation/" + id, {
        source: initial.items[id].source,
        force: true,
        model,
      });
    if (process.argv.includes("--check")) {
      for (const model of ["Qwen3-8B", "HY-MT1.5-7B", "Qwen3-8B"]) {
        const t = performance.now(),
          v = await job(1, model);
        log(
          model,
          v.active.ms,
          "total",
          Math.round(performance.now() - t),
          v.versions.length,
        );
        assert.equal(v.active.model, model);
      }
      const t = performance.now();
      for (let i = 0; i < 20; i++) await state();
      log("avg cache ms", (performance.now() - t) / 20);
      await btn("双语").click();
      await p.locator("article .zh-text").first().waitFor();
      await p.waitForTimeout(7000);
      log("cache", (await state()).count);
      await p.screenshot({ path: "../.tools/3b.png" });
      return;
    }
    const start = performance.now();
    const elapsed = () => Math.floor((performance.now() - start) / 1000);
    const audio = p.locator("audio");
    const playing = () =>
      p.waitForFunction(
        () => {
          const a = document.querySelector("audio");
          return a && !a.paused && a.currentTime > 0.1;
        },
        undefined,
        { timeout: 60000 },
      );
    await btn("Play All").click();
    await btn("双语").click();
    await playing();
    log("started", elapsed());
    await api("preparation", { ids: ids.slice(8, 30) });
    await btn("Prepare translations").click();
    const panel = p.locator(".translation-panel");
    await panel
      .locator("select")
      .nth(1)
      .selectOption({ label: "All matching" });
    await panel.getByText("Prepare missing", { exact: true }).click();
    await panel.locator("progress").waitFor();
    await panel.getByText("Pause", { exact: true }).click();
    await panel.getByText("Resume", { exact: true }).click();
    await panel.getByText("Cancel pending").click();
    await panel.getByText("Close", { exact: true }).click();
    await p.waitForTimeout(2000);
    await btn("Prepare translations").click();
    await panel.getByText("Prepare missing", { exact: true }).click();
    await p.waitForTimeout(1000);
    await panel.getByText("Close", { exact: true }).click();
    let tick = 0,
      stalls = 0,
      last = -1,
      regens = 0,
      reloads = 0,
      changes = 0,
      playedSeconds = 0;
    while (elapsed() < 1800) {
      const v = await audio.evaluate((a) => ({
        t: a.currentTime,
        paused: a.paused,
      }));
      if (v.t > last && last >= 0) playedSeconds += v.t - last;
      if (v.t === last || v.paused) stalls++;
      else stalls = 0;
      last = v.t;
      if (
        await p.getByText("Listening completed", { exact: true }).isVisible()
      ) {
        log("queue completed", elapsed());
        await p.keyboard.press("Shift+x");
        await p.waitForTimeout(500);
        await btn("Play All").click();
        await playing();
      }
      if (stalls === 3)
        log(
          "stalled",
          elapsed(),
          await p
            .locator(".listen-bar")
            .textContent()
            .catch(() => "-"),
        );
      if (stalls > 5) throw Error("audio stopped");
      if (tick % 6 === 0) {
        const status = await state();
        log("progress", elapsed(), {
          starts,
          ends,
          mediaErrors,
          translated,
          bad,
          regens,
          reloads,
          changes,
          versions: status.count,
        });
        await btn(["中文", "EN", "双语"][(tick / 6) % 3]).click();
        if (tick >= 12) {
          const id = 1 + ((tick / 6) % 6);
          const v = await job(id);
          assert.equal(v.active.model, "Qwen3-8B");
          if (tick % 12 === 0) {
            const a = await api("entries/" + id + "/audio/regenerate", {});
            for (let i = 0; i < 100; i++) {
              const j = await api("audio/jobs/" + a.id);
              if (j.state === "ready") {
                regens++;
                break;
              }
              if (j.state === "failed") throw Error("audio generation failed");
              await p.waitForTimeout(300);
            }
          }
        }
      }
      if (tick % 24 === 9) {
        await p
          .locator("nav button")
          .filter({ hasText: "Business" })
          .first()
          .click();
        await p.waitForTimeout(1200);
        await btn("All categories").click();
        changes++;
      }
      if (tick === 42 || tick === 95) {
        await p.reload();
        await p
          .getByRole("button", { name: /Resume listening/ })
          .click({ timeout: 20000 });
        await playing();
        reloads++;
      }
      tick++;
      await p.waitForTimeout(9500);
    }
    assert.deepEqual(baseline(await all()), baseline(items));
    log("finished", elapsed(), {
      starts,
      ends,
      mediaErrors,
      translated,
      bad,
      regens,
      reloads,
      changes,
      playedSeconds,
      faults,
    });
    assert(
      ends > 20 &&
        regens > 0 &&
        changes > 0 &&
        reloads === 2 &&
        !mediaErrors &&
        !faults.length,
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
