import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./local-audio",
  testMatch: ["**/endurance.spec.ts", "**/large-list.spec.ts"],
  workers: 1,
  timeout: 150000,
  use: { browserName: "firefox", baseURL: "http://127.0.0.1:8082" },
  webServer: {
    command: ".venv\\Scripts\\python.exe tests/browser_server.py --endurance",
    cwd: "../backend",
    url: "http://127.0.0.1:8082/api/health",
    timeout: 15000,
  },
});
