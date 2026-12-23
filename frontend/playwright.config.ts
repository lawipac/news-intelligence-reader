import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: { browserName: "firefox", baseURL: "http://127.0.0.1:8081" },
  webServer: {
    command: ".venv\\Scripts\\python.exe tests/browser_server.py",
    cwd: "../backend",
    url: "http://127.0.0.1:8081/api/health",
    timeout: 15000,
  },
});
