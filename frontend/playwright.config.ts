import { defineConfig, devices } from '@playwright/test'

// End-to-end tests run against the real FastAPI app serving the built front end,
// with a fresh database seeded from the same synthetic data every time.
const port = 8514
const dataDir = process.env.PW_DATA_DIR ?? `/tmp/pike-e2e-${Date.now()}`

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]],
  use: {
    baseURL: `http://127.0.0.1:${port}/`,
    trace: 'retain-on-failure',
    viewport: { width: 1440, height: 1000 },
    ...(process.env.PW_CHROME ? { launchOptions: { executablePath: process.env.PW_CHROME } } : {}),
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1000 } } }],
  webServer: {
    command: `uv run uvicorn app.main:app_factory --factory --port ${port}`,
    cwd: '../backend',
    env: { PIKE_DATA_DIR: dataDir, PIKE_STATIC_DIR: '../frontend/dist', ANTHROPIC_API_KEY: '', PIKE_LLM: 'replay' },
    url: `http://127.0.0.1:${port}/api/health`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
})
