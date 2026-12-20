import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 90_000,
  use: { baseURL: process.env.CIVICTRACE_URL || 'http://127.0.0.1:8000', actionTimeout: 12000, trace: 'retain-on-failure', ...devices['Desktop Chrome'] },
})
