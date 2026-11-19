import { defineConfig } from '@playwright/test';

// Phase 5: E2E against the REAL FastAPI server (server/app.py, synthetic bundle) + a production build that has
// VITE_API_URL baked in. Separate from playwright.config.ts so the default E2E keeps testing the no-server build.
const PORT = 4190;
const API_PORT = 8010;
const API = `http://127.0.0.1:${API_PORT}`;

export default defineConfig({
  testDir: './e2e-live',
  fullyParallel: true,
  workers: 2,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  reporter: [['list']],
  use: { baseURL: `http://localhost:${PORT}`, channel: 'chrome', trace: 'retain-on-failure' },
  projects: [
    { name: 'desktop-1440', use: { viewport: { width: 1440, height: 1000 } } },
    { name: 'mobile-375', use: { viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true } },
  ],
  webServer: [
    {
      command: `node scripts/run-api.mjs ${API_PORT}`,
      url: `${API}/api/health`,
      env: { YNB_ALLOWED_ORIGINS: `http://localhost:${PORT}` },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npm run data:stage && npx tsc -b && npx vite build --outDir dist-live && npx vite preview --outDir dist-live --port ${PORT} --strictPort`,
      url: `http://localhost:${PORT}`,
      env: { VITE_API_URL: API },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
