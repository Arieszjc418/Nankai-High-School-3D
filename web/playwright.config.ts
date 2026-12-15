import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'tests',
  testMatch: '**/*.spec.ts',
  outputDir: '../.build/reviews/browser/playwright',
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 12_000 },
  use: {
    browserName: 'chromium', headless: true,
    launchOptions: { args: ['--enable-unsafe-swiftshader'] },
    viewport: { width: 1440, height: 900 },
    locale: 'zh-CN', serviceWorkers: 'block', screenshot: 'only-on-failure',
  },
});
