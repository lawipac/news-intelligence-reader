// Build with --mode playback --outDir ../.tools/failurepreview.
// Only the synthetic playback server supplies login and sample articles.
const { chromium, expect } = require("@playwright/test");
const path = require("node:path");
const origin = "http://127.0.0.1:8096";
(async () => {
  const health = await (await fetch(origin + "/api/health")).json();
  expect(health.synthetic).toBe(true);
  const browser = await chromium.launch({ channel: "msedge" });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(9000);
    let sample,
      resolved = false;
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      const u = url.pathname;
      if (u === "/" || /^\/assets\/[\w.-]+$/.test(u))
        return route.fulfill({
          path: path.join(
            __dirname,
            "../.tools/failurepreview",
            u === "/" ? "index.html" : u,
          ),
        });
      if (u === "/api/entries") {
        const res = await route.fetch();
        sample = (await res.json()).items[0];
        return route.fulfill({ response: res });
      }
      if (u === "/api/translation/failures") {
        const items =
          sample && !resolved
            ? [
                {
                  id: sample.id,
                  source: "a".repeat(64),
                  reason: "Sample translation failed",
                  failed: Date.now(),
                },
              ]
            : [];
        return route.fulfill({ json: { items, total: items.length } });
      }
      if (
        sample &&
        u === "/api/translation/" + sample.id &&
        route.request().method() === "POST"
      ) {
        expect(route.request().postDataJSON()).toEqual({
          source: "a".repeat(64),
        });
        resolved = true;
        return route.fulfill({ json: {} });
      }
      return route.continue();
    });
    await page.goto(origin);
    await page.getByLabel("Username").fill("iris");
    await page.locator("input[type=password]").fill("reader-demo");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.locator("article").first().waitFor();
    const button = page.getByRole("button", { name: /Failed translations/ });
    await button.click();
    const main = page.locator("main:visible");
    await expect(main.locator("h2")).toHaveText(sample.title);
    await expect(button.locator("sup")).toHaveText("1");
    await main.getByText("Sample translation failed").waitFor();
    await main.getByRole("button", { name: "Retry translation" }).click();
    await main.getByText("No failed translations.").waitFor();
    await expect(button.locator("sup")).toHaveCount(0);
    await page
      .getByRole("button", { name: "All categories", exact: true })
      .click();
    await page.locator("article:visible").first().waitFor();
    expect(errors).toEqual([]);
    console.log(
      "PASS failed category, article detail, retry, badge, navigation",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message.slice(0, 480));
  process.exitCode = 1;
});
