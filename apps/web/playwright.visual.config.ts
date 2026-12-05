import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

/**
 * Visual regression (SG-31 Part C). Screens render against the mock Supabase and API in
 * e2e/visual/mock-backend.ts, so the app must be built with both public URLs pointing at it:
 * `uv run sg test visual` does the build, the pseudo-locale and the run. Baselines are Linux
 * screenshots made in CI (label a PR `visual-baseline`); local runs on another OS only compare
 * when VISUAL_LOCAL_BASELINES is set.
 */
const port = Number(process.env.VISUAL_PORT ?? 3200);
const baseURL = process.env.VISUAL_BASE_URL ?? `http://localhost:${port}`;
const isCI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "./e2e/visual",
  outputDir: "./test-results/visual",
  snapshotPathTemplate: "{testDir}/__screenshots__/{platform}/{arg}{ext}",
  fullyParallel: true,
  workers: 4,
  forbidOnly: isCI,
  retries: 0,
  reporter: [
    ["list"],
    ["junit", { outputFile: path.resolve(__dirname, "../../ops/reports/test/junit-visual.xml") }],
    ["html", { open: "never", outputFolder: "playwright-report-visual" }],
  ],
  globalSetup: "./e2e/visual/global-setup.ts",
  expect: {
    toHaveScreenshot: { maxDiffPixelRatio: 0.001, animations: "disabled", caret: "hide" },
  },
  use: {
    baseURL,
    timezoneId: "America/New_York",
    locale: "en-US",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 900 } },
    },
  ],
  webServer: process.env.VISUAL_BASE_URL
    ? undefined
    : {
        command: `pnpm exec next start -p ${port}`,
        cwd: path.resolve(__dirname),
        url: `${baseURL}/trust`,
        reuseExistingServer: !isCI,
        timeout: 120_000,
        stdout: "ignore",
      },
});
