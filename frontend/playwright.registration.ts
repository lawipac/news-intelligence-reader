import { defineConfig } from "@playwright/test";
const baseURL = "http://127.0.0.1:18109";
export default defineConfig({
  testDir: "./registration-tests",
  workers: 1,
  outputDir: "../.tools/3k-browser",
  use: {
    browserName: "chromium",
    channel: "msedge",
    baseURL,
    launchOptions: {
      args: [
        "--disable-background-networking",
        "--disable-component-update",
        "--no-proxy-server",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
      ],
    },
  },
  webServer: {
    command: ".venv\\Scripts\\python.exe sample_registration.py --test",
    cwd: "../backend",
    url: baseURL + "/api/health",
    timeout: 20000,
  },
});
