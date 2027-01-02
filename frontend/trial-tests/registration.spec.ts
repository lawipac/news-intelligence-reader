import { test, expect } from "@playwright/test";
import { resolve } from "node:path";
const origin = "https://registration.example.invalid";
const root = resolve("../.tools/3k15e-site");
for (const mode of ["off", "closed", "invited", "admin", "queue save denied"]) {
  test("accounts build · " + mode, async ({ page }) => {
    let enabled = mode === "invited";
    const audio = mode === "queue save denied";
    let finished = audio;
    const saves: unknown[] = [];
    if (enabled) await page.clock.install();
    const requests: string[] = [];
    await page.route("**/*", async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      if (url.origin !== origin) return route.abort();
      const path = url.pathname;
      if (path === "/" || path === "/admin")
        return route.fulfill({ path: resolve(root, "index.html") });
      if (/^\/assets\/[\w.-]+\.(js|css)$/.test(path))
        return route.fulfill({ path: resolve(root, path.slice(1)) });
      requests.push(path);
      if (finished) {
        if (audio && path === "/api/listening/session") {
          if (req.method() === "PUT") {
            saves.push(req.postDataJSON().rows);
            return route.fulfill({ status: saves.length === 1 ? 403 : 200, json: {} });
          }
          return route.fulfill({ json: {
            limit: 500, gap: 1200, reverse: false,
            queue: { rows: [{ id: 12, state: "pending" }], current: 12, position: 0, listened: 0, complete: false },
          } });
        }
        if (path === "/api/auth/session" || path === "/api/connection")
          return route.fulfill({ json: {
            username: "trial", admin: false, device: "new", workspace: "new",
            preferences: {}, source: "live", remaining: 3600, starterRefresh: audio ? undefined : "unconfirmed",
            audio, api_version: 2, capabilities: {
              audio, audio_preparation: audio, batch_regeneration: audio, audio_diagnostics: audio,
            },
          } });
        if (path === "/api/categories") return route.fulfill({ json: [] });
        if (path === "/api/entries")
          return route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 30, historyAvailable: true } });
        if (path === "/api/counts")
          return route.fulfill({ json: { unread: 0, starredUnread: 0, categories: {}, starredCategories: {} } });
      }
      if (path === "/api/auth/session") {
        if (mode === "admin")
          return route.fulfill({
            json: {
              username: "admin",
              device: "test",
              admin: true,
              workspace: "mock",
              preferences: {},
            },
          });
        return route.fulfill({
          status: 401,
          json: { detail: "Sign in required" },
        });
      }
      if (path === "/api/registration")
        return route.fulfill({
          status: mode === "off" ? 404 : 200,
          json: { enabled },
        });
      if (path === "/api/manage/registration/trial") {
        enabled = req.postDataJSON().enabled;
        return route.fulfill({ json: { enabled } });
      }
      if (
        path === "/api/registration/send" ||
        path === "/api/registration/verify"
      )
        return route.fulfill({ json: {} });
      if (path === "/api/registration/finish") {
        const data = req.postDataJSON();
        finished =
          data.starter === true &&
          data.email === "trial@lawipac.com" &&
          Object.keys(data).length === 3;
        return route.fulfill({ json: { ready: true } });
      }
      if (path === "/api/manage/users" || path === "/api/manage/audit")
        return route.fulfill({ json: [] });
      return route.fulfill({ status: 404, json: { detail: "Unavailable" } });
    });
    const status = page.waitForResponse(
      (r) => r.url() === origin + "/api/registration",
    );
    await page.goto(origin + (mode === "admin" ? "/admin" : "/"));
    await status;
    if (audio) {
      const bar = page.locator(".listen-bar");
      await page.getByRole("button", { name: "Close audio bar and clear queue" }).click({timeout: 5000});
      const retry = page.getByRole("button", {name: "Retry saving"});
      await expect(retry).toBeVisible();
      await expect(bar).toHaveCount(0);
      await retry.click();
      await expect.poll(() => saves).toEqual([[], []]);
      await expect(retry).toHaveCount(0);
      await expect(bar).toHaveCount(0);
      return;
    }
    if (mode === "admin") {
      await page.getByText(/Private registration trial/).click();
      await page.getByLabel("Confirm administrator password").fill("synthetic");
      await page.getByRole("button", { name: "Open trial" }).click();
      await expect(
        page.getByRole("button", { name: "Close trial" }),
      ).toBeVisible();
      await expect(
        page.getByLabel("Confirm administrator password"),
      ).toHaveValue("");
      return;
    }
    await expect(page.getByText(/v3K\.16/).first()).toBeVisible();
    const create = page.getByRole("button", { name: "Create account" });
    await expect(page.getByRole("button", { name: "Sign in" })).toBeEnabled();
    if (!enabled) {
      await expect(create).toHaveCount(0);
      return;
    }
    await create.click();
    await page.getByLabel("Email address").fill("trial@lawipac.com");
    await page.getByRole("button", { name: "Send verification code" }).click();
    await expect(page.getByText(/mock inbox/i)).toHaveCount(0);
    await page.getByLabel("Verification code", { exact: true }).fill("001234");
    await page.getByRole("button", { name: "Verify code" }).click();
    await page.getByLabel("New password").fill("synthetic registration test");
    await page
      .getByLabel("Confirm password")
      .fill("synthetic registration test");
    await create.click();
    await expect.poll(() => finished).toBe(true);
    await expect(page.getByText(/couldn't confirm the first refresh/)).toBeVisible();
    await page.clock.fastForward(61000);
    await expect(page.getByText(/No articles have arrived yet/)).toBeVisible();
    const reads = () => requests.filter(p => p === "/api/entries").length;
    const count = reads();
    await page.clock.fastForward(15000);
    expect(reads()).toBe(count);
    expect(requests.filter(p => p === "/api/registration/finish")).toHaveLength(1);
    expect(requests).not.toContain("/api/registration/inbox");
  });
}
