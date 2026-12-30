import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  // The tests of the field app change what the others would see. Those of the office only look.
  projects: [
    { name: "field", testIgnore: "accessibility.spec.ts", workers: 1 },
    { name: "office", testMatch: "accessibility.spec.ts", fullyParallel: true },
  ],
  workers: 5,
  forbidOnly: Boolean(process.env["CI"]),
  use: {
    ...devices["Pixel 7"],
    baseURL: "http://localhost:8765",
    trace: "retain-on-failure",
  },
  webServer: [
    { script: "server.py", port: 8765 },
    { script: "office_server.py", port: 8766 },
  ].map(({ script, port }) => ({
    command: `python ${script}`,
    cwd: "e2e",
    url: `http://localhost:${port}/health/`,
    timeout: 60_000,
    stderr: "ignore" as const,
  })),
});
