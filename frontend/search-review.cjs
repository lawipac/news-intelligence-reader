// Run only against an isolated synthetic playback preview.
const { chromium, expect } = require("@playwright/test");
const origin = "http://127.0.0.1:8098";
(async () => {
  expect((await (await fetch(origin + "/api/health")).json()).synthetic).toBe(
    true,
  );
  const b = await chromium.launch({ channel: "msedge" });
  try {
    const p = await b.newPage();
    p.setDefaultTimeout(6500);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (r) =>
      new URL(r.request().url()).origin === origin ? r.continue() : r.abort(),
    );
    await p.goto(origin);
    await p.getByLabel("Username").fill("jo");
    await p.locator("input[type=password]").fill("reader-demo");
    const btn = (name) => p.getByRole("button", { name, exact: true });
    await btn("Sign in").click();
    await p.locator("article").first().waitFor();
    await expect(btn("Search article history")).toBeEnabled();
    await p.keyboard.press("/");
    const keywords = p.getByLabel("English keywords");
    await expect(keywords).toBeFocused();
    await p.keyboard.type("AI/ML");
    await expect(keywords).toHaveValue("AI/ML");
    await p.keyboard.press("Escape");
    await expect(keywords).toBeHidden();
    async function search(q) {
      await btn("Search article history").click();
      const input = p.getByLabel("English keywords");
      await input.fill(q);
      await input.press("Enter");
      await expect(p.locator("main:visible h1")).toContainText(q);
      await expect(p.locator("nav .query").first()).toBeEnabled();
    }
    const long = "Test search with a very long phrase and no matching articles";
    await search("briefing");
    await expect(p.locator("article:visible")).toHaveCount(30);
    await btn("Load more").click();
    await expect(p.locator("article:visible")).toHaveCount(60);
    await search(long);
    const numbers = p.locator("nav .query .ordinal");
    await expect(numbers).toHaveText(["1.", "2."]);
    const row = p.locator("nav .query").filter({ hasText: long });
    await expect(row).toHaveAttribute("title", long);
    await expect(row.locator("sup")).toHaveCount(0);
    expect(
      await row
        .locator(".keyword")
        .evaluate((e) => e.scrollWidth > e.clientWidth),
    ).toBe(true);
    await btn("Remove search: " + long).click();
    await expect(row).toHaveCount(0);
    await expect(numbers).toHaveText(["1."]);
    await btn("Undo").click();
    await expect(numbers).toHaveText(["1.", "2."]);
    await expect(row).toHaveCount(1);
    await p.waitForLoadState("networkidle");
    await p.reload();
    await expect(numbers).toHaveText(["1.", "2."]);
    await expect(row).toHaveCount(1);
    await btn("Search").click();
    await expect(row).toBeHidden();
    await btn("Search").click();
    await row.click();
    await expect(p.locator("article:visible")).toHaveCount(0);
    await btn("Remove search: " + long).click();
    await btn("Remove search: briefing").click();
    await expect(p.locator("nav .query")).toHaveCount(0);
    expect(errors).toEqual([]);
    console.log(
      "PASS popup, results, pagination, tooltip, truncation, zero, removal, undo, persistence and tree",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e.message.slice(0, 700));
  process.exitCode = 1;
});
