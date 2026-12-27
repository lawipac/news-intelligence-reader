import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./multi-tests",
  workers: 1,
  use: { browserName: "firefox", baseURL: "http://127.0.0.1:8197" },
  webServer: {
    command: "python.exe sample_accounts.py --test",
    cwd: "../backend",
    url: "http://127.0.0.1:8197/api/health",
    timeout: 20000,
  },
});
