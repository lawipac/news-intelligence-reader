import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./trial-tests",
  outputDir: "../.tools/trial-browser",
  workers: 1,
  use: {
    browserName: "chromium",
    channel: "msedge",
    serviceWorkers: "block",
    launchOptions: {
      args: [
        "--disable-background-networking",
        "--disable-component-update",
        "--no-proxy-server",
        "--host-resolver-rules=MAP * ~NOTFOUND",
      ],
    },
  },
});
