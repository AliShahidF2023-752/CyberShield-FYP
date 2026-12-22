import { defineConfig } from "@playwright/test";

const e2eApiPort = process.env.E2E_API_PORT ?? "8002";
const e2eFrontendPort = process.env.E2E_FRONTEND_PORT ?? "5174";
const e2eApiBase = `http://localhost:${e2eApiPort}`;

// Keep E2E isolated from a developer's running dev stack so the test-only
// rate-limit setting is actually applied.
process.env.E2E_API_BASE = `${e2eApiBase}/api/v1`;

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
    baseURL: `http://localhost:${e2eFrontendPort}`,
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
        `cd ../backend && RATE_LIMIT_ENABLED=false FRONTEND_URL=http://localhost:${e2eFrontendPort} .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${e2eApiPort}`,
      url: `${e2eApiBase}/api/v1/health`,
      timeout: 30_000,
      reuseExistingServer: true,
    },
    {
      command: `VITE_API_BASE=${e2eApiBase}/api/v1 npm run dev -- --port ${e2eFrontendPort} --bypass-lock`,
      url: `http://localhost:${e2eFrontendPort}`,
      timeout: 30_000,
      reuseExistingServer: true,
    },
    // Mailpit is a real dependency of the cybershield journey (delivery +
    // simulation-header checks). Start it for the E2E run so those stages
    // exercise real messages instead of silently skipping on ECONNREFUSED.
    // Setup installs it via `brew install mailpit` (scripts/setup.sh).
    {
      command: "mailpit",
      url: "http://localhost:8025/",
      timeout: 30_000,
      reuseExistingServer: true,
    },
  ],
});
