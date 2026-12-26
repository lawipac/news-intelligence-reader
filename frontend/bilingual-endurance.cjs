// Only against sample_bilingual.py --endurance, with its disposable data.
const { firefox } = require("playwright");
const assert = require("node:assert/strict");
const base = "http://127.0.0.1:8082";
const log = (...s) => console.log(new Date().toISOString(), ...s);
async function run() {
  const browser = await firefox.launch({
    firefoxUserPrefs: { "media.autoplay.default": 0 },
  });
  try {
    const p = await browser.newPage({ viewport: { width: 1366, height: 850 } });
    p.setDefaultTimeout(60000);
    await p.route("**/*", (r) =>
      r
        .request()
        .url()
        .startsWith(base + "/")
        ? r.continue()
        : r.abort(),
    );
    let faults = 0,
      rejected = 0;
    p.on("pageerror", (e) => {
      faults++;
      log("page error", e.name);
    });
    p.on("response", (r) => {
      if (r.status() >= 400) {
        rejected++;
        log("http", r.status(), new URL(r.url()).pathname.split("/")[2]);
      }
    });
    await p.goto(base);
    await p.getByLabel("Owner password").fill("browser-fixture");
    await p.getByRole("button", { name: "Sign in" }).click();
    await p.locator("article").first().waitFor();
    const mode = p.getByLabel("Listening mode", { exact: true });
    await mode.waitFor();
    await p.evaluate(() => {
      window.events = [];
      for (const e of ["playing", "ended", "error"]) {
        document.addEventListener(
          e,
          (event) => {
            if (
              event.target.getAttribute?.("aria-label") !== "Article narration"
            )
              return;
            window.events.push({
              e,
              ms: performance.now(),
              lang: document.querySelector(".language-tag")?.dataset.lang,
              id: document.querySelector("article[data-playing]")?.dataset
                .track,
              duration: event.target.duration,
            });
          },
          true,
        );
      }
    });
    const duration = process.argv.includes("--smoke") ? 40000 : 900000;
    if (await p.getByText("Discard", { exact: true }).isVisible())
      await p.getByText("Discard", { exact: true }).click();
    for (const m of ["en", "zh", "en-zh", "zh-en"]) {
      await mode.selectOption(m);
      await p.evaluate(() => (window.events = []));
      await p.getByRole("button", { name: "Play All", exact: true }).click();
      await p.locator("article[data-playing=playing]").first().waitFor();
      const start = performance.now();
      let last = 0,
        lastCount = 0,
        stalled = 0;
      log("begin", m);
      while (performance.now() - start < duration) {
        await p.waitForTimeout(
          Math.max(1, Math.min(5000, duration - (performance.now() - start))),
        );
        const status = await p.evaluate(() => ({
          events: window.events.length,
          info: document.querySelector(".voice-info .meta")?.textContent,
          notice: document
            .querySelector(".listen-message")
            ?.textContent.slice(0, 100),
        }));
        if (status.events === lastCount) stalled += 5;
        else stalled = 0;
        lastCount = status.events;
        if (performance.now() - start - last > 59000 || stalled >= 40) {
          log("heartbeat", m, status);
          last = performance.now() - start;
        }
        if (stalled >= 60) throw Error("Playback stalled");
      }
      const events = await p.evaluate(() => window.events);
      const languages = m.split("-"),
        clips = events.filter((x) => x.e === "playing");
      const transitions = [],
        bad = clips.filter(
          (c, j) => c.lang !== languages[j % languages.length],
        ).length;
      for (let j = 1; j < events.length; j++) {
        const a = events[j - 1],
          b = events[j];
        if (a.e === "ended" && b.e === "playing")
          transitions.push(
            Math.round(b.ms - a.ms - (a.id === b.id ? 800 : 1200)),
          );
      }
      transitions.sort((a, b) => a - b);
      const summary = {
        m,
        elapsed: (performance.now() - start) / 1000,
        starts: clips.length,
        ends: events.filter((x) => x.e === "ended").length,
        errors: events.filter((x) => x.e === "error").length,
        bad,
        p50: transitions[Math.floor(transitions.length * 0.5)],
        p95: transitions[Math.floor(transitions.length * 0.95)],
        max: transitions.at(-1),
        faults,
        rejected,
      };
      log("result", JSON.stringify(summary));
      await p.locator("article h2 button").first().focus();
      await p.keyboard.press("Shift+x");
      await p.locator(".language-tag").waitFor({ state: "detached" });
      assert(!bad && !summary.errors && !faults && clips.length >= 2);
    }
    log(
      "complete",
      await p.evaluate(async () => {
        const a = await (await fetch("/api/audio/diagnostics")).json();
        return { cache: a.cache, metrics: a.metrics };
      }),
    );
  } finally {
    await browser.close();
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
