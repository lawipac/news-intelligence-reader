import { test, expect, type Page } from "@playwright/test";
async function login(p: Page, user: string) {
  await p.goto("/");
  await p.getByLabel("Username").fill(user);
  await p.locator("input[type=password]").fill("reader-demo");
  await p.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(p.locator(".reader-version")).toHaveText("v3H.22");
  await expect(p.getByRole("article").first()).toBeVisible();
}
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
test("feed tree, scope, persistence and discovery", async ({ page: p }) => {
  await login(p, "bob");
  const arrow = p.locator(".branch button").first();
  const ms = await arrow.evaluate(async (b) => {
    const t = performance.now();
    b.click();
    await new Promise(requestAnimationFrame);
    return performance.now() - t;
  });
  console.log("First expansion ms", ms);
  await expect(p.locator(".leaf").first()).toBeVisible();
  const f = p.locator(".leaf").first();
  const name = await f.getAttribute("title");
  await f.click();
  await expect(
    p.getByRole("heading", { level: 1, name: name!, exact: true }),
  ).toBeVisible();
  await expect(p.getByRole("article").first()).toBeVisible();
  await p.reload();
  await expect(f).toBeVisible();
  await button(p, "Add subscription").click();
  await p
    .getByLabel("Feed or website URL")
    .fill("https://science.example.invalid");
  await button(p, "Discover feeds").click();
  await p.getByRole("button", { name: /Latest news · rss/ }).click();
  await p.getByLabel("Feed title").fill("Science report");
  await button(p, "Subscribe to feed").click();
  await button(p, "Edit Science report").click();
  await p.getByLabel("Disable updates").check();
  await button(p, "Save feed").click();
  await expect(button(p, "Edit Science report").locator("..")).toContainText(
    "Disabled",
  );
  p.once("dialog", (d) => d.accept());
  await button(p, "Unsubscribe Science report").click();
  await expect(button(p, "Edit Science report")).toHaveCount(0);
});
test("category and OPML preview, duplicate handling and export", async ({
  page: p,
}) => {
  await login(p, "eve");
  await button(p, "Manage subscriptions").click();
  await button(p, "Categories").click();
  await p.getByLabel("Category name").fill("Sample section");
  await button(p, "Add category").click();
  await button(p, "Edit Sample section").click();
  p.once("dialog", (d) => d.accept());
  await button(p, "Delete category").click();
  await expect(button(p, "Edit Sample section")).toHaveCount(0);
  await button(p, "OPML").click();
  const file = {
    name: "feeds.opml",
    mimeType: "application/xml",
    buffer: Buffer.from(
      '<opml><body><outline text="Weather" xmlUrl="https://weather.example.invalid/rss"/></body></opml>',
    ),
  };
  await p.getByLabel("Preview OPML").setInputFiles(file);
  await button(p, "Confirm import").click();
  await expect(p.getByText("Imported 1 subscriptions.")).toBeVisible();
  await p.getByLabel("Preview OPML").setInputFiles(file);
  await expect(p.getByText(/1 duplicates/)).toBeVisible();
  const download = p.waitForEvent("download");
  await button(p, "Export my public feeds").click();
  expect((await download).suggestedFilename()).toBe("subscriptions.opml");
});
test("admin creates and enables a synthetic user", async ({ page: p }) => {
  await login(p, "alice");
  await button(p, "Account menu").click();
  await p.getByText("Administration", { exact: true }).click();
  await button(p, "Create user").click();
  await p.getByLabel("Username").fill("reviewperson");
  await p.getByLabel("Allow Reader access").check();
  await p.getByLabel("New password", { exact: true }).fill("synthetic-only");
  await p.getByLabel("Repeat new password").fill("synthetic-only");
  await p.getByLabel("Your current password").fill("reader-demo");
  await button(p, "Confirm create user").click();
  await expect(p.getByText("reviewperson", { exact: true })).toBeVisible();
  await p.getByText("Back to Reader").click();
  await expect(p.getByRole("article").first()).toBeVisible();
});
test("mobile profile, role boundaries and settings", async ({ page: p }) => {
  await p.setViewportSize({ width: 375, height: 760 });
  await login(p, "dana");
  await button(p, "Account menu").click();
  await expect(p.getByText("Administration", { exact: true })).toHaveCount(0);
  await button(p, "Profile and security").click();
  await p.getByLabel("Time zone").selectOption("UTC");
  await button(p, "Save profile").click();
  await expect(p.getByText("Confirmed", { exact: true })).toBeVisible();
  await button(p, "Feeds").click();
  expect(
    await p
      .locator("dialog.manage")
      .evaluate((e) => e.scrollWidth - e.clientWidth),
  ).toBeLessThan(2);
});

test("management keeps playback mounted and cached expansion responsive", async ({
  page: p,
}, info) => {
  await login(p, "alice");
  await p.locator("article .voice-action").first().click();
  await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  await button(p, "Manage subscriptions").click();
  expect(
    await button(p, "Refresh eligible feeds").evaluate(
      (e) => e.getBoundingClientRect().width,
    ),
  ).toBeGreaterThan(120);
  await p
    .locator("dialog.manage")
    .screenshot({ path: info.outputPath("library.png") });
  await button(p, "Refresh eligible feeds").click();
  await expect(p.getByText("Eligible refresh requested")).toBeVisible();
  await button(p, "Close library").click();
  await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  await button(p, "Account menu").click();
  await p.getByText("Administration", { exact: true }).click();
  await expect(button(p, "Create user")).toBeVisible();
  await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  await p.getByText("Back to Reader").click();
  const times = await p
    .locator(".branch button")
    .first()
    .evaluate(async (button) => {
      const result = [];
      for (let i = 0; i < 40; i++) {
        const start = performance.now();
        button.click();
        await new Promise(requestAnimationFrame);
        if (button.getAttribute("aria-expanded") === "true")
          result.push(performance.now() - start);
      }
      return result.sort((a, b) => a - b);
    });
  const p95 = times[Math.ceil(times.length * 0.95) - 1];
  console.log("Cached expansion p95 ms", p95);
  expect(p95).toBeLessThan(100);
});
test("access removal ends the affected user's session and preserves subscriptions", async ({
  browser,
  page: p,
}) => {
  await login(p, "alice");
  const other = await browser.newPage();
  try {
    await login(other, "grace");
    await expect(other.locator(".branch").first()).toBeVisible();
    const categories = await other.locator(".branch").count();
    expect(categories).toBeGreaterThan(0);
    await button(p, "Account menu").click();
    await p.getByText("Administration", { exact: true }).click();
    const row = p.locator(".directory3h .line").filter({ hasText: "grace" });
    for (const enabled of [false, true]) {
      await row.getByText("Access", { exact: true }).click();
      await p.getByLabel("Allow Reader access").setChecked(enabled);
      await p.getByLabel("Your current password").fill("reader-demo");
      await button(p, "Confirm change reader access").click();
      await expect(row).toContainText(
        enabled ? "Reader enabled" : "Reader disabled",
      );
      if (!enabled) {
        await other.reload();
        await expect(other.getByLabel("Username")).toBeVisible();
      }
    }
    await login(other, "grace");
    await expect(other.locator(".branch")).toHaveCount(categories);
  } finally {
    await other.close();
  }
});
