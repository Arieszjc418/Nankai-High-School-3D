import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'tests',
  testMatch: '**/*.spec.ts',
  outputDir: '../.build/reviews/browser/playwright',
  workers: 1,
  // A desktop test exercises the entire atlas or all six routes in a single
  // offline session. Bound each interaction separately from the SwiftShader run.
  timeout: 360_000,
  expect: { timeout: 12_000 },
  use: {
    browserName: 'chromium', headless: true,
    actionTimeout: 15_000,
    launchOptions: { args: ['--enable-unsafe-swiftshader'] },
    viewport: { width: 1440, height: 900 },
    locale: 'zh-CN', serviceWorkers: 'block', screenshot: 'only-on-failure',
  },
});
