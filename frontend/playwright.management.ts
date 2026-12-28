import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./management-tests",
  workers: 1,
  use: { browserName: "firefox", baseURL: "http://127.0.0.1:8094" },
  webServer: {
    command: "python.exe sample_management.py --test",
    cwd: "../backend",
    url: "http://127.0.0.1:8094/api/health",
    timeout: 20000,
  },
});
