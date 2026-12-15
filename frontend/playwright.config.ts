import { defineConfig } from "@playwright/test"

/**
 * Watchable demo of the whole site (`npm run demo`): a visible Chromium window with
 * every action slowed to 600 ms, a video of the run and a screenshot per step.
 * Needs the backend on :8000 and the dev server on :5173 (or BASE_URL).
 * HEADLESS=1 runs it without a window (same checks, for CI or a quick re-run).
 */
const headless = process.env.HEADLESS === "1"

export default defineConfig({
  testDir: "./e2e",
  testMatch: "demo.spec.ts",
  outputDir: "./test-results/demo-artifacts",
  timeout: 10 * 60_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.BASE_URL ?? "http://127.0.0.1:5173",
    headless,
    viewport: { width: 1440, height: 900 },
    video: { mode: "on", size: { width: 1440, height: 900 } },
    launchOptions: { slowMo: headless ? 0 : 600 },
    actionTimeout: 20_000,
  },
  projects: [
    { name: "desktop", grepInvert: /@mobile/ },
    {
      name: "mobile",
      grep: /@mobile/,
      use: { viewport: { width: 390, height: 844 }, video: { mode: "on", size: { width: 390, height: 844 } } },
    },
  ],
})
