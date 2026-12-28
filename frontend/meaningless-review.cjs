const { chromium, expect } = require("@playwright/test");
// Run against sample_playback.py --meaningless with the playback build.
const origin =
  process.env.STUB_TEST_PORT === "8101"
    ? "http://127.0.0.1:8101"
    : "http://127.0.0.1:8096";
(async () => {
  const browser = await chromium.launch({ channel: "msedge" });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(7000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) =>
      new URL(r.request().url()).origin === origin ? r.continue() : r.abort(),
    );
    expect((await (await fetch(origin + "/api/health")).json()).synthetic).toBe(
      true,
    );
    await page.goto(origin);
    await page.getByLabel("Username").fill("iris");
    await page.locator("input[type=password]").fill("reader-demo");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.locator("article").first().waitFor();
    const button = page.getByRole("button", { name: /Meaningless/ });
    await expect(button.locator("sup")).toHaveText("2");
    await expect(page.locator("main:visible")).not.toContainText(
      "1234sampleletters",
    );
    await button.click();
    const main = page.locator("main:visible");
    await expect(main.locator("article")).toHaveCount(2);
    await expect(main).toContainText("no meaningful text to translate");
    const del = main
      .getByRole("button", { name: "Delete from Reader" })
      .first();
    page.once("dialog", (d) => d.dismiss());
    await del.click();
    await expect(main.locator("article")).toHaveCount(2);
    page.once("dialog", (d) => d.accept());
    await del.click();
    await expect(main.locator("article")).toHaveCount(1);
    await page.reload();
    await expect(button.locator("sup")).toHaveText("1");
    expect(errors).toEqual([]);
    console.log(
      "PASS classification, badge, reason, cancel, delete and refresh",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
