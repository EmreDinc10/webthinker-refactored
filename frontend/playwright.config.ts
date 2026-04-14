import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  /** Default run is fast and mocked; use `npm run test:e2e:agentic` for long real-backend benchmarks. */
  testMatch: "**/ui.spec.ts",
  use: { baseURL: "http://localhost:3000" },
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3000",
    reuseExistingServer: !process.env.CI,
  },
});
