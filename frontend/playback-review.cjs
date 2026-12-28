// Run against backend/sample_playback.py only. Accelerate the two languages with short PCM fixtures.
const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
(async () => {
  const origin = "http://127.0.0.1:8096";
  const health = await (await fetch(origin + "/api/health")).json();
  assert.equal(health.synthetic, true);
  assert.equal(health.version, "3H.22");
  const b = await chromium.launch({
    channel: "msedge",
    args: ["--autoplay-policy=no-user-gesture-required"],
  });
  try {
    const p = await b.newPage({ viewport: { width: 1130, height: 740 } });
    p.on("pageerror", (e) => console.error(e.message));
    p.setDefaultTimeout(15000);
    const pcm = Buffer.alloc(44 + 4800);
    pcm.write("RIFF");
    pcm.writeUInt32LE(pcm.length - 8, 4);
    pcm.write("WAVEfmt ", 8);
    pcm.writeUInt32LE(16, 16);
    pcm.writeUInt16LE(1, 20);
    pcm.writeUInt16LE(1, 22);
    pcm.writeUInt32LE(24000, 24);
    pcm.writeUInt32LE(48000, 28);
    pcm.writeUInt16LE(2, 32);
    pcm.writeUInt16LE(16, 34);
    pcm.write("data", 36);
    pcm.writeUInt32LE(pcm.length - 44, 40);
    for (let i = 44; i < pcm.length; i += 2)
      pcm.writeInt16LE(Math.round(100 * Math.sin(i / 12)), i);
    await p.route("**/*", (route) => {
      const u = new URL(route.request().url());
      if (u.origin !== origin) return route.abort();
      if (/^\/api\/audio\/(en|zh)\d+$/.test(u.pathname))
        return route.fulfill({ body: pcm, contentType: "audio/wav" });
      return route.continue();
    });
    const all = process.argv.includes("--all");
    const count = all ? 64 : 517;
    await p.addInitScript(
      ({ all, count }) => {
        const limit = all ? 30 : 500;
        const original = window.fetch.bind(window);
        const report = (window.report = {
          seen: [],
          read: [],
          errors: [],
          order: [],
          done: false,
        });

        window.fetch = async (url, opt) => {
          const path = String(url).split("?")[0];
          const job = path.match(
            /^\/api\/(?:entries\/(\d+)\/audio|mandarin\/(\d+)\/)/,
          );
          if (job)
            return Response.json({
              state: "ready",
              clip: job[1] ? "en" + job[1] : "zh" + job[2],
            });
          if (path === "/api/listening/session") {
            if (!opt?.body)
              return Response.json({
                gap: 0,
                limit,
                reverse: false,
                lookahead: 2,
              });
            if (JSON.parse(opt.body).complete) report.done = true;
            return Response.json({ saved: true });
          }
          if (path.startsWith("/api/listening/lease/"))
            return Response.json({ active: true });
          if (path.startsWith("/api/audio/metadata")) return Response.json({});
          if (path === "/api/listening/snapshot") {
            const res = await original(url, opt);
            const data = await res.clone().json();
            data.rows = data.rows.slice(0, limit);
            report.order = data.rows.map((r) => r.id);
            if (data.rows.length !== limit)
              report.errors.push("short snapshot");
            return Response.json({ ...data, total: count, partial: true });
          }
          if (path === "/api/entries") {
            const data = await (await original(url, opt)).json();
            data.total = all ? count : Math.max(0, count - report.read.length);
            data.items = data.items.slice(
              0,
              Math.max(0, data.total - data.offset),
            );
            for (const row of data.items)
              if (
                report.order.length >= limit &&
                !report.order.includes(row.id)
              )
                report.order.push(row.id);
            return Response.json(data);
          }
          if (path.endsWith("/status") && path.startsWith("/api/entries/")) {
            const id = Number(path.split("/")[3]);
            if (report.read.length === 24)
              await new Promise((r) => setTimeout(r, 45));
            const res = await original(url, opt);
            if (!res.ok) report.errors.push("read " + res.status);
            else report.read.push(id);
            return res;
          }
          const r = await original(url, opt);
          if (path === "/api/auth/login" || path === "/api/auth/session") {
            const data = await r.clone().json();
            if (data.preferences) {
              Object.assign(data.preferences, {
                "reader.mode": "en-zh",
                "reader.languageGap": "0",
                "reader.follow": "smart",
              });
              return Response.json(data);
            }
          }
          return r;
        };
        document.addEventListener(
          "playing",
          (e) => {
            const key = new URL(e.target.src).pathname.split("/").pop();
            const id = Number(key.slice(2));
            report.seen.push(key);
            const n = report.seen.length;
            requestAnimationFrame(() => {
              const el = document.querySelector(
                'article[data-playing="playing"]',
              );
              if (
                !el ||
                +el.dataset.track !== id ||
                el.dataset.language !== key.slice(0, 2)
              ) {
                report.errors.push("wrong row " + key);
                return;
              }
              const rect = el.getBoundingClientRect();
              const top =
                document.querySelector(".live-toolbar")?.getBoundingClientRect()
                  .bottom || 0;
              const bottom = document
                .querySelector(".listen-bar")
                .getBoundingClientRect().top;
              if (rect.top < top - 1 || rect.bottom > bottom + 1)
                report.errors.push([key, rect.top, rect.bottom, top, bottom]);
              if (
                n === 61 &&
                document.querySelector(
                  'article[data-track="' + report.order[0] + '"]',
                )
              )
                report.errors.push("previous page retained");
              if (n === 12 || n === 68) {
                window.dispatchEvent(new WheelEvent("wheel"));
                window.scrollTo(0, 0);
              }
              if (n === 40)
                document.querySelector("article").style.paddingBottom = "600px";
            });
          },
          true,
        );
      },
      { all, count },
    );
    await p.goto(origin);
    await p.getByLabel("Username").fill(all ? "frank" : "dana");
    await p.locator("input[type=password]").fill("reader-demo");
    await p.getByRole("button", { name: "Sign in", exact: true }).click();
    await p.locator("article").first().waitFor();
    if (all)
      await p
        .getByRole("button", { name: "All articles", exact: true })
        .click();
    await p.waitForTimeout(550);
    console.log("mode", await p.locator(".mode-picker").inputValue());
    await p.getByRole("button", { name: "Play All", exact: true }).click();
    for (let j = 0; j < 600; j++) {
      await p.waitForTimeout(3000);
      const r = await p.evaluate(() => [
        report.order.length,
        report.seen.length,
        report.read.length,
        report.errors.slice(0, 2),
        report.done,
        document.querySelector(".voice-info")?.innerText,
        document.querySelectorAll("article").length,
      ]);
      if (j % 5 === 0 || r[4]) console.log(...r);
      if (r[4] && (all || r[2] === count)) break;
      if (
        (j === 2 && r[1] < 2) ||
        r[3].length ||
        (r[4] && r[1] !== count * 2)
      ) {
        console.log((await p.locator("body").innerText()).slice(-420));
        break;
      }
    }
    const r = await p.evaluate(() => report);
    assert.equal(r.order.length, count);
    assert.equal(new Set(r.order).size, count);
    assert.deepEqual(r.errors, []);
    assert.equal(r.seen.length, count * 2);
    assert.deepEqual(
      r.seen,
      r.order.flatMap((id) => ["en" + id, "zh" + id]),
    );
    if (!all) assert.deepEqual(r.read, r.order);
    assert(r.done);
    console.log(
      "PASS",
      count,
      "articles",
      r.seen.length,
      "clips",
      r.read.length,
      "confirmed reads",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e.message.slice(0, 500));
  process.exitCode = 1;
});
