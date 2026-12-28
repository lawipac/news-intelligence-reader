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
    await p.goto(origin);
    await p.getByLabel("Username").fill("eve");
    await p.locator("input[type=password]").fill("reader-demo");
    await btn("Sign in").click();
    await p.locator("article").first().waitFor();
    console.log("initial", await p.locator(".mode-picker").inputValue());
    await p.locator(".mode-picker").selectOption("en-zh");
    await p.waitForTimeout(1300);
    if (await p.locator(".listen-main").count())
      await p.locator(".listen-main").click();
    else await btn("Play All").click();
    const active = p.locator("article[data-playing=playing]");
    await active.waitFor();
    const id = await active.getAttribute("data-track");
    console.log("started", id, await p.locator(".voice-info").innerText());
    await p.mouse.move(700, 420);
    await p.mouse.wheel(0, 2400);
    await p.waitForTimeout(500);
    assert((await active.boundingBox()).y < 0);
    await p.keyboard.press("l");
    await p.waitForTimeout(400);
    assert((await active.boundingBox()).y >= 0);
    await p
      .locator("article[data-playing=playing][data-language=zh]")
      .waitFor();
    assert.equal(await active.getAttribute("data-track"), id);
    console.log("Mandarin", id);
    await p.mouse.wheel(0, 2300);
    await p.waitForFunction((id) => {
      const e = document.querySelector("article[data-playing=playing]");
      return e && e.dataset.track !== id && e.getBoundingClientRect().top > 0;
    }, id);
    console.log("next", await p.locator(".voice-info").innerText());
    await p.waitForSelector('article.read[data-track="' + id + '"]');
    await btn("Close audio bar and clear queue").click();
    console.log("PASS unmodified mock backend");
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
