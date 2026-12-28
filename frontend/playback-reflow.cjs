const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
(async () => {
  const origin = "http://127.0.0.1:8096";
  assert((await (await fetch(origin + "/api/health")).json()).synthetic);
  const browser = await chromium.launch({
    channel: "msedge",
    args: ["--autoplay-policy=no-user-gesture-required"],
  });
  const p = await browser.newPage({ viewport: { width: 1240, height: 780 } });
  const btn = (name) => p.getByRole("button", { name, exact: true });
  p.on("pageerror", (e) => console.log("error", e.message));
  p.on("response", (r) => {
    if (r.status() >= 400) console.log(r.status(), new URL(r.url()).pathname);
  });
  p.setDefaultTimeout(25000);
  try {
    let ids;
    await p.route("**/api/entries?*", async (route) => {
      const res = await route.fetch();
      const data = await res.json();
      ids = data.items.map((r) => r.id);
      await route.fulfill({
        response: res,
        json: { ...data, total: 2, items: data.items.slice(0, 2) },
      });
    });
    await p.route("**/api/listening/snapshot?*", async (route) => {
      const res = await route.fetch();
      const data = await res.json();
      await route.fulfill({
        response: res,
        json: {
          ...data,
          rows: [data.rows[1], data.rows[0], data.rows[2]],
          partial: false,
          total: 3,
        },
      });
    });
    await p.goto(origin);
    await p.getByLabel("Username").fill("frank");
    await p.locator("input[type=password]").fill("reader-demo");
    await btn("Sign in").click();
    await p.locator("article").first().waitFor();
    await btn("Play All").click();
    async function verify(i) {
      const row = p.locator(
        'article[data-playing=playing][data-track="' + ids[i] + '"]',
      );
      await row.waitFor();
      await p.waitForTimeout(350);
      const box = await row.boundingBox();
      const bar = await p.locator(".listen-bar").boundingBox();
      assert(box.y >= 0 && box.y + box.height <= bar.y + 1);
      console.log("verified row", i + 1);
    }
    await verify(0);
    await btn("Next queued article").click();
    await verify(1);
    await p
      .locator("article")
      .first()
      .evaluate((el) => (el.style.paddingBottom = "920px"));
    await verify(1);
    await btn("Next queued article").click();
    await verify(2);
    assert.equal(await p.locator(".queue-extra").count(), 1);
    await btn("Close audio bar and clear queue").click();
    await p.locator(".queue-extra").waitFor({ state: "detached" });
    console.log(
      "PASS snapshot reorder, late layout shift, missing row recovery",
    );
  } catch (e) {
    console.log((await p.locator("body").innerText()).slice(-470));
    throw e;
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message.slice(0, 380));
  process.exitCode = 1;
});
