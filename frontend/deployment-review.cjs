// Offline review of the actual accounts bundle. Every request is intercepted.
const { firefox } = require("playwright");
const path = require("node:path");
const assert = require("node:assert/strict");
(async () => {
  const root = path.resolve(process.argv[2]);
  const browser = await firefox.launch();
  try {
    for (const width of [1366, 360]) {
      const page = await browser.newPage({
        viewport: { width, height: 850 },
        serviceWorkers: "block",
      });
      const writes = [];
      await page.route("**/*", (route) => {
        const req = route.request();
        const url = new URL(req.url());
        if (url.origin !== "https://reader.invalid") return route.abort();
        const p = url.pathname;
        if (req.method() !== "GET") {
          writes.push(p);
          return route.abort();
        }
        if (p === "/admin")
          return route.fulfill({ path: path.join(root, "index.html") });
        if (/^\/assets\/[a-zA-Z0-9_.-]+$/.test(p))
          return route.fulfill({ path: path.join(root, p) });
        if (p === "/api/auth/session")
          return route.fulfill({
            json: {
              admin: true,
              device: "fixture",
              username: "sample",
              preferences: {},
            },
          });
        if (p === "/api/services")
          return route.fulfill({
            json: {
              revision: "2e8c9d13bc71".padEnd(40, "a"),
              providers: [
                { name: "English", state: "Ready" },
                { name: "Translation", state: "Ready" },
                { name: "Mandarin", state: "Unavailable" },
              ],
              deployment: {
                dependencies: {
                  Miniflux: true,
                  English: true,
                  Translation: true,
                  Mandarin: false,
                },
                state: "deferred",
                at: 1800000000,
                rollback: true,
                automatic: true,
                update: true,
                history: [
                  {
                    state: "healthy",
                    at: 1799999000,
                    revision: "b".repeat(40),
                  },
                ],
              },
            },
          });
        return route.fulfill({ json: [] });
      });
      await page.goto("https://reader.invalid/admin");
      page.setDefaultTimeout(5000);
      await page.getByText("Reader build and AI services").click();
      await page.getByRole("button", { name: "Check services" }).click();
      const status = page.getByRole("region", { name: "Deployment status" });
      await status.getByText("Deployment history").click();
      assert.match(await status.innerText(), /Update pending/);
      assert.match(await status.innerText(), /bbbbbbbbbbbb/);
      assert.equal(await status.getByRole("button").count(), 0);
      assert.equal(
        await status.evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
        true,
      );
      assert.deepEqual(writes, []);
      if (process.argv[3])
        await page.screenshot({
          path: path.join(process.argv[3], "admin-" + width + ".png"),
          fullPage: true,
        });
      await page.close();
      console.log("Read-only deployment review passed", width);
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
