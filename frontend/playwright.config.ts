import { defineConfig } from '@playwright/test'

const win = process.platform === 'win32'
export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 120000,
  expect: { timeout: 20000 },
  reporter: 'list',
  use: {
    actionTimeout: 15000,
    channel: process.env.SMOKE_CHANNEL || (win ? 'chrome' : undefined),
    viewport: { width: 1500, height: 1020 },
    screenshot: 'only-on-failure',
  },
  globalSetup: './e2e/setup.ts',
})
