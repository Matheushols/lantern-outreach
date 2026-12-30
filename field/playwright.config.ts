import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  // The tests share one server and one database.
  workers: 1,
  forbidOnly: Boolean(process.env["CI"]),
  use: {
    ...devices["Pixel 7"],
    baseURL: "http://localhost:8765",
    trace: "retain-on-failure",
  },
  webServer: {
    command: "python server.py",
    cwd: "e2e",
    url: "http://localhost:8765/health/",
    timeout: 60_000,
    stderr: "ignore",
  },
});
