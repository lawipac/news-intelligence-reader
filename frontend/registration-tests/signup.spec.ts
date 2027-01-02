import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.route("**/*", (r) =>
    new URL(r.request().url()).origin === "http://127.0.0.1:18109"
      ? r.continue()
      : r.abort(),
  );
  await page.goto("/");
});
for (const starter of [true, false]) {
  test(
    starter ? "recommended library" : "empty mobile library",
    async ({ page }) => {
      if (!starter) await page.setViewportSize({ width: 360, height: 760 });
      let reads = 0;
      if (starter) {
        await page.route("http://127.0.0.1:18109/api/entries?*", async (route) => {
          if (++reads === 1) return route.continue();
          return route.fulfill({ json: {
            total: 1, offset: 0, limit: 30, historyAvailable: true,
            items: [{
              id: 51, title: "The first morning bulletin", sourceTitle: "Demo",
              excerpt: "Synthetic arrival", originalUrl: null, createdAt: null,
              publishedAt: null, status: "unread", starred: false, activity: {},
            }],
          } });
        });
      }
      const button = (name: string) =>
        page.getByRole("button", { name, exact: true });
      await button("Create account").click();
      const email = page.getByLabel("Email address");
      for (const domain of ["gmail.com", "hotmail.com", "sub.lawipac.com"]) {
        await email.fill("example@" + domain);
        await button("Send verification code").click();
        await expect(page.getByRole("alert")).toContainText(
          "Email domain not allowed",
        );
      }
      const name = starter ? "tester" : "mobile";
      await email.fill(name + "@LAWIPAC.COM");
      await button("Send verification code").click();
      await button("Open mock inbox").click();
      const code = (await page.locator(".message").innerText()).match(
        /\b\d{6}\b/,
      )![0];
      await page.getByLabel("Verification code", { exact: true }).fill(code);
      await button("Verify code").click();
      await page.getByLabel("New password").fill("synthetic long password");
      await page
        .getByLabel("Confirm password")
        .fill("synthetic wrong password");
      await button("Create account").click();
      await expect(page.getByRole("alert")).toContainText(
        "Passwords do not match",
      );
      await page.getByLabel("New password").fill("synthetic long password");
      await page.getByLabel("Confirm password").fill("synthetic long password");
      if (!starter) await page.getByLabel("Add recommended").uncheck();
      expect(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
      ).toBeTruthy();
      await button("Create account").click();
      await expect(page.getByRole("heading", { name: /Unread/ })).toBeVisible();
      await expect(page.getByText(/v3K\.16/).first()).toBeAttached();
      const welcome = page.getByRole("heading", { name: "Welcome to News Intelligence Reader" });
      if (starter) {
        await expect(welcome).toBeVisible();
        await expect(page.getByText(/requested your first articles/)).toBeVisible();
        await expect(
          page.getByText("Business", { exact: true }).first(),
        ).toBeVisible();
        await expect(page.getByText("The first morning bulletin").first()).toBeVisible({ timeout: 12000 });
        await expect(welcome).toHaveCount(0);
        expect(reads).toBe(2);
      } else {
        await expect(page.getByText("No articles in this view.")).toBeVisible();
        await expect(welcome).toHaveCount(0);
      }
    },
  );
}
test("admin controls", async ({ page }) => {
  await page.getByLabel("Username").fill("alice");
  await page.getByLabel("Password", { exact: true }).fill("reader-demo");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: /Unread/ })).toBeVisible();
  await page.goto("/admin");
  await page.getByText(/Registration · Open/).click();
  await page.getByText("Preview version").click();
  await expect(page.getByText("7 categories · 14 feeds")).toBeVisible();
  await page.getByText("Publish starter library").click();
  await expect(page.getByText("Published version 2.")).toBeVisible();
  await page.getByText("Send test email").click();
  await expect(page.getByText("Delivered to mock SMTP.")).toBeVisible();
  await page.getByLabel("Allow new accounts").uncheck();
  await page.getByText("Save registration settings").click();
  await expect(page.getByText(/Registration · Closed/)).toBeVisible();
});
