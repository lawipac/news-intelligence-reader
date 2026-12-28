// Build with --mode playback --outDir ../.tools/glasspreview.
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
    let saved;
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
            "../.tools/glasspreview",
            u === "/" ? "index.html" : u,
          ),
        });
      if (u === "/api/translation/failures")
        return route.fulfill({ json: { items: [], total: 0 } });
      if (
        u === "/api/preferences" &&
        "reader.barOpacity" in route.request().postDataJSON()
      ) {
        saved = route.request().postDataJSON()["reader.barOpacity"];
        return route.fulfill({ json: {} });
      }
      if (u === "/api/audio/preferences" && route.request().method() === "PUT")
        return route.fulfill({ json: {} });
      if (u === "/api/auth/session" && saved) {
        const response = await route.fetch();
        const data = await response.json();
        data.preferences["reader.barOpacity"] = saved;
        return route.fulfill({ response, json: data });
      }
      return route.continue();
    });
    await page.goto(origin);
    await page.getByLabel("Username").fill("iris");
    await page.locator("input[type=password]").fill("reader-demo");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.locator("article").first().waitFor();
    const btn = (name) => page.getByRole("button", { name, exact: true });
    const bar = page.locator(".listen-bar");
    if (!(await bar.isVisible())) await btn("Play All").click();
    await expect(bar).toHaveCSS("background-color", "rgba(25, 35, 47, 0.25)");
    await expect(bar).toHaveCSS("backdrop-filter", /blur/);
    await expect(bar).toHaveCSS("opacity", "1");
    const slider = page.getByRole("slider", { name: "Audio bar opacity" });
    await btn("Audio settings").click();
    await expect(slider).toHaveValue("25");
    await expect(btn("Save preferences")).toHaveCSS(
      "background-color",
      "rgb(139, 188, 245)",
    );
    await slider.press("End");
    await expect(bar).toHaveCSS("background-color", "rgb(25, 35, 47)");
    await btn("Close audio settings").click();
    await expect(bar).toHaveCSS("background-color", "rgba(25, 35, 47, 0.25)");
    await btn("Audio settings").click();
    await slider.press("ArrowLeft");
    await btn("Save preferences").click();
    await expect.poll(() => saved).toBe("24");
    await page.reload();
    await btn("Audio settings").click();
    await expect(slider).toHaveValue("24");
    expect(errors).toEqual([]);
    console.log("PASS glass opacity, preview, cancel, save and reload");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e.message.slice(0, 500));
  process.exitCode = 1;
});
