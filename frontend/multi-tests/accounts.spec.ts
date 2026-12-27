import { test, expect, type Page } from "@playwright/test";
async function login(p: Page, user: string) {
  await p.goto("/");
  await p.getByLabel("Username").fill(user);
  await p.locator("input[type=password]").fill("reader-demo");
  await p.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(p.getByRole("article").first()).toBeVisible();
  await expect(p.locator(".reader-version")).toHaveText("v3G.17");
}
const menu = (p: Page) => p.getByRole("button", { name: "Account menu" });
test("directory only with administrator privileges and account switching", async ({
  page: p,
}) => {
  await login(p, "alice");
  await menu(p).click();
  await p.getByText("Administration", { exact: true }).click();
  await expect(p.locator("tbody tr")).toHaveCount(11);
  await p.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(p.locator("tbody tr")).toHaveCount(11);
  await p.getByLabel("Back to Reader").click();
  await menu(p).click();
  await p.getByText("Sign out", { exact: true }).click();
  await expect(p.getByLabel("Username")).toBeVisible();
  await login(p, "bob");
  await menu(p).click();
  await expect(p.locator("dialog.account")).toContainText("Standard user");
  await expect(p.getByText("Administration", { exact: true })).toHaveCount(0);
  await p.getByText("Connected devices").click();
  await expect(p.getByText("This session")).toBeVisible();
  await expect(p.getByText("Other session")).toHaveCount(0);
});
test("phone layout, sign-in error and remembered login", async ({
  page: p,
}) => {
  await p.setViewportSize({ width: 375, height: 760 });
  await p.goto("/");
  await p.getByLabel("Username").fill("charlie");
  await p.locator("input[type=password]").fill("invalid");
  await p.getByText("Sign in", { exact: true }).last().click();
  await expect(p.getByRole("alert")).toContainText("Check");
  await p.locator("input[type=password]").fill("reader-demo");
  await p.getByRole("checkbox").check();
  await p.getByRole("button", { name: "Sign in" }).click();
  await expect(menu(p)).toBeVisible();
  await p.reload();
  await expect(p.getByRole("article").first()).toBeVisible();
  expect(
    (await p.context().cookies()).find((c) => c.name === "reader3g")?.expires,
  ).toBeGreaterThan(Date.now() / 1000 + 29 * 86400);
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBeTruthy();
  await menu(p).click();
  p.once("dialog", (d) => d.accept());
  await p.getByText("Sign out all devices").click();
  await expect(p.getByLabel("Username")).toBeVisible();
});
test("parallel accounts keep playback and saved queue independent", async ({
  browser,
}) => {
  const a = await browser.newPage(),
    b = await browser.newPage();
  await Promise.all([login(a, "dana"), login(b, "eve")]);
  for (const p of [a, b]) {
    await p.locator("article .voice-action").first().click();
    await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  }
  await a
    .getByRole("button", { name: "Close audio bar and clear queue" })
    .click();
  await expect(b.locator("article[data-playing=playing]")).toHaveCount(1);
  await a.close();
  await b.close();
});

test("a second device can take over and sign out both devices", async ({
  browser,
}) => {
  const a = await browser.newPage(),
    b = await browser.newPage();
  await Promise.all([login(a, "frank"), login(b, "frank")]);
  for (const p of [a, b]) {
    await p.locator("article .voice-action").first().click();
    await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  }
  await expect(a.locator("article[data-playing=paused]")).toHaveCount(1, {
    timeout: 7000,
  });
  await expect(b.locator("article[data-playing=playing]")).toHaveCount(1);
  await menu(b).click();
  await b.getByText("Connected devices").click();
  await expect(b.getByText("Other session")).toBeVisible();
  await b.getByLabel("Back to account").click();
  b.once("dialog", (d) => d.accept());
  await b.getByText("Sign out all devices").click();
  await expect(b.getByLabel("Username")).toBeVisible();
  await a.reload();
  await expect(a.getByLabel("Username")).toBeVisible();
  await a.close();
  await b.close();
});
test("five independent browser players advance while three accounts prepare bilingual batches", async ({
  browser,
}) => {
  test.setTimeout(60000);
  const users = ["grace", "henry", "iris", "jo", "kim"];
  const pages = await Promise.all(
    users.map(async (user) => {
      const p = await browser.newPage();
      await login(p, user);
      return p;
    }),
  );
  await Promise.all(
    pages.slice(0, 3).map(async (p) => {
      await p.getByRole("button", { name: "Prepare", exact: true }).click();
      const d = p.getByRole("dialog", { name: "Prepare audio" });
      await d
        .getByRole("button", { name: "Prepare missing", exact: true })
        .click();
      await expect(d).toContainText("Prepare ·");
      await d.getByRole("button", { name: "Close", exact: true }).click();
      await expect(d).not.toBeVisible();
    }),
  );
  await Promise.all(
    pages.map(async (p) => {
      await p.locator("article .voice-action").first().click();
      await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
    }),
  );
  await Promise.all(
    pages.map(async (p) => {
      await expect
        .poll(() =>
          p.evaluate(() =>
            Array.from(document.querySelectorAll("audio")).some(
              (a) => !a.paused && a.currentTime > 1,
            ),
          ),
        )
        .toBeTruthy();
    }),
  );
  for (const p of pages) await p.close();
});

test("account language and pronunciation survive another account using this device", async ({
  page: p,
}) => {
  await login(p, "alice");
  await p.getByRole("button", { name: "中文", exact: true }).click();
  const openReview = async () => {
    await p.getByRole("button", { name: "Prepare", exact: true }).click();
    const dialog = p.getByRole("dialog", { name: "Prepare audio" });
    await dialog
      .getByRole("button", { name: "System status", exact: true })
      .click();
    await dialog.getByText(/Pronunciation review/).click();
    await expect(dialog.getByText("Good", { exact: true })).toBeVisible();
    return dialog;
  };
  let dialog = await openReview();
  await dialog.getByRole("button", { name: "Good", exact: true }).click();
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await menu(p).click();
  await p.getByText("Sign out", { exact: true }).click();
  await expect(p.getByLabel("Username")).toBeVisible();
  await login(p, "bob");
  await expect(p.getByLabel("Listening mode", { exact: true })).toHaveValue(
    "en",
  );
  dialog = await openReview();
  await expect(dialog.getByText(/Pronunciation review/)).toContainText(
    "0 / 100",
  );
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await menu(p).click();
  await p.getByText("Sign out", { exact: true }).click();
  await expect(p.getByLabel("Username")).toBeVisible();
  await login(p, "alice");
  await expect(p.getByLabel("Listening mode", { exact: true })).toHaveValue(
    "zh",
  );
  dialog = await openReview();
  await expect(dialog.getByText(/Pronunciation review/)).toContainText(
    "1 / 100",
  );
});

test("administration preserves playback, scroll and browser history", async ({
  page: p,
}) => {
  await login(p, "alice");
  await p.locator("article .voice-action").first().click();
  await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  const before = await p.evaluate(() => performance.timeOrigin);
  await p.evaluate(() => window.scrollTo(0, 350));
  await menu(p).click();
  const offset = await p.evaluate(() => scrollY);
  await p.getByText("Administration", { exact: true }).click();
  await expect(p.locator("tbody tr")).toHaveCount(11);
  await expect(p).toHaveURL(/\/admin$/);
  await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
  await p.goBack();
  await expect(menu(p)).toBeVisible();
  await expect.poll(() => p.evaluate(() => scrollY)).toBe(offset);
  await p.goForward();
  await expect(p.locator("tbody tr")).toHaveCount(11);
  await p.getByLabel("Back to Reader").click();
  expect(await p.evaluate(() => performance.timeOrigin)).toBe(before);
  await expect(p.locator("article[data-playing=playing]")).toHaveCount(1);
});

test("only full playback marks read and bilingual waits for both tracks", async ({
  page: p,
}) => {
  test.setTimeout(45000);
  await login(p, "bob");
  const writes: string[] = [];
  p.on("request", (r) => {
    if (r.method() === "PUT" && r.url().endsWith("/status"))
      writes.push(r.postDataJSON().status);
  });
  const first = p.locator("article").first();
  const play = async () => {
    await first.locator(".voice-action").click();
    await expect(first).toHaveAttribute("data-playing", "playing");
  };
  const media = p.locator("audio").first();
  await play();
  await media.evaluate((a: HTMLAudioElement) => {
    a.currentTime = a.duration - 0.25;
  });
  await expect(first).not.toHaveAttribute("data-playing", "playing");
  expect(writes).toEqual([]);
  await play();
  await media.evaluate((a: HTMLAudioElement) => a.pause());
  await expect(first).toHaveAttribute("data-playing", "paused");
  expect(writes).toEqual([]);
  await media.evaluate((a: HTMLAudioElement) => {
    a.playbackRate = 4;
    return a.play();
  });
  await expect(first).toHaveClass(/\bread\b/, { timeout: 13000 });
  expect(writes).toEqual(["read"]);
  await first.getByRole("button", { name: /Mark as unread/ }).click();
  await expect(first).toHaveClass(/unread/);
  await p.getByRole("button", { name: "双语", exact: true }).click();
  await play();
  await media.evaluate((a: HTMLAudioElement) => {
    a.playbackRate = 4;
    return new Promise<void>((resolve) =>
      a.addEventListener("ended", () => resolve(), { once: true }),
    );
  });
  expect(writes).toEqual(["read", "unread"]);
  await expect(first).toHaveAttribute("data-playing", "playing");
  await media.evaluate((a: HTMLAudioElement) => {
    a.playbackRate = 4;
  });
  await expect(first).toHaveClass(/\bread\b/, { timeout: 13000 });
  expect(writes).toEqual(["read", "unread", "read"]);
});
