// Used only by the isolated, synthetic endurance launcher.
const { firefox } = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const base = "http://127.0.0.1:8088/";
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
(async () => {
  const pwd = fs.readFileSync(0, "utf8");
  const browser = await firefox.launch({
    firefoxUserPrefs: { "media.volume_scale": "0.0" },
  });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(15000);
    await page.route("**/*", (r) =>
      r.request().url().startsWith(base) ? r.continue() : r.abort(),
    );
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.name));
    await page.goto(base);
    await page.getByLabel("Owner password").fill(pwd);
    const button = (name) => page.getByRole("button", { name, exact: true });
    await button("Sign in").click();
    await page.locator("article .voice-action").first().waitFor();
    await page
      .getByText("Discard", { exact: true })
      .click({ timeout: 1500 })
      .catch(() => {});
    const mode = page.getByLabel("Listening mode", { exact: true });
    await mode.selectOption("en-zh");
    await page.evaluate(() => {
      window.stats = {
        playing: 0,
        ended: 0,
        error: 0,
        stalled: 0,
        events: {},
        starts: [],
      };
      let t = 0;
      document.addEventListener(
        "click",
        (e) => {
          if (
            e.target.closest("button")?.getAttribute("aria-label") ===
              "Play All" ||
            e.target.closest(".voice-action")
          )
            t = performance.now();
        },
        true,
      );
      for (const key of ["playing", "ended", "error", "stalled"])
        document.addEventListener(
          key,
          (e) => {
            if (e.target.getAttribute?.("aria-label") !== "Article narration")
              return;
            window.stats[key]++;
            if (key === "playing") {
              if (t) {
                window.stats.starts.push(Math.round(performance.now() - t));
                t = 0;
              }
              const lang = document.querySelector(
                "article[data-language][data-playing]",
              )?.dataset.language;
              window.stats.events[lang] = (window.stats.events[lang] || 0) + 1;
            }
          },
          true,
        );
    });
    const playing = page.locator('article[data-playing="playing"]');
    for (let i = 0; i < 5; i++) {
      await page.locator("article .voice-action").nth(i).click();
      await playing.waitFor();
      await button("Pause playback").click();
      await page.locator("article[data-playing=paused]").waitFor();
      await button("Resume playback").click();
      await playing.waitFor();
      await page.keyboard.press("Shift+x");
      await page
        .locator("article[data-playing]")
        .waitFor({ state: "detached" });
    }
    await button("Play All").click();
    await playing.waitFor();
    let last = Date.now(),
      beat = 0,
      previous = "",
      moves = 0;
    while (!fs.existsSync(process.argv[2])) {
      if (await button("Replay").isVisible()) await button("Replay").click();
      const state = await page.evaluate(() => {
        const a = document.querySelector(
          'audio[aria-label="Article narration"]',
        );
        return { at: a?.currentTime, stats: window.stats };
      });
      const stamp = state.at + "-" + state.stats.playing;
      if (previous !== stamp) {
        last = Date.now();
        previous = stamp;
      }
      assert(Date.now() - last < 60000, "playback stalled");
      assert.equal(errors.length + state.stats.error, 0);
      if (
        process.argv[3] === "1" &&
        Date.now() > Number(process.argv[4]) + 3600000 + 600000 * moves &&
        moves < 5 &&
        (await playing.isVisible())
      ) {
        await page.keyboard.press(moves % 2 ? "Shift+k" : "Shift+j");
        moves++;
      }
      if (Date.now() - beat >= 60000) {
        beat = Date.now();
        console.log(JSON.stringify({ at: beat, ...state.stats, moves }));
      }
      await delay(1000);
    }
    console.log(
      JSON.stringify({
        final: true,
        ...(await page.evaluate(() => window.stats)),
        moves,
      }),
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
