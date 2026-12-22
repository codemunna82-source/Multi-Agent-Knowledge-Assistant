import { defineConfig } from "@playwright/test";

// Runs the real API (throw-away database) and the production build of the web app, then drives Chrome through them.
// Needs: Postgres with PostGIS, Redis, and Google Chrome (or `npx playwright install chromium` and drop `channel`).
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: "http://localhost:3100", channel: process.env.PLAYWRIGHT_CHANNEL === "chromium" ? undefined : "chrome", acceptDownloads: true, trace: "retain-on-failure" },
  webServer: [
    { command: "bash e2e/start-api.sh", url: "http://localhost:8100/api/v1/health", timeout: 120_000, reuseExistingServer: false },
    {
      command: "npm run build && npx next start -p 3100",
      url: "http://localhost:3100",
      timeout: 240_000,
      reuseExistingServer: false,
      env: { NEXT_PUBLIC_API_URL: "http://localhost:8100" },
    },
  ],
});
