import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  retries: 1,
  // The login rate limiter is 5 per 15 min per IP (in-memory). The two specs
  // together perform >5 logins, so run them serially in ONE worker and give
  // each test a fresh browser context. Without this the 6th login 429s.
  workers: 1,
  fullyParallel: false,
  use: {
    baseURL: "http://localhost:5173",
    trace: "on-first-retry",
  },
  projects: [
    {
      name: "chromium",
      use: { browserName: "chromium" },
    },
  ],
  webServer: [
    {
      // RATE_LIMIT_ENABLED=false only for the E2E run: the harness logs in
      // many times from one IP and would otherwise hit the 5/15-min limiter.
      // Production/dev installs keep the default (enabled).
      command:
        "cd ../backend && RATE_LIMIT_ENABLED=false .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8001",
      url: "http://localhost:8001/api/v1/health",
      timeout: 30_000,
      reuseExistingServer: true,
    },
    {
      command: "npm run dev",
      url: "http://localhost:5173",
      timeout: 30_000,
      reuseExistingServer: true,
    },
  ],
});