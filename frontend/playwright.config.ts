import { defineConfig } from "@playwright/test";
const server = (port: number, flag = "") => ({
  command: ".venv\\Scripts\\python.exe tests/browser_server.py " + flag,
  cwd: "../backend",
  url: "http://127.0.0.1:" + port + "/api/health",
  timeout: 15000,
});
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: { browserName: "firefox", baseURL: "http://127.0.0.1:8081" },
  webServer: [
    server(5173, "--queue"),
    server(8086, "--bilingual"),
    server(8081),
    server(8082, "--preview"),
    server(8083, "--development"),
    server(8084, "--writes"),
    server(8085, "--interactive"),
  ],
});
