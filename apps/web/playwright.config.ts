import { defineConfig } from "@playwright/test";

/**
 * Reference flight on desktop browsers (B-004). Real device numbers for
 * iPhone and iPad come from ?autorun=1 in Safari, see README.
 * The dev server is started automatically unless BL_BASE_URL is set.
 */
const baseURL = process.env.BL_BASE_URL ?? "http://localhost:5173";

export default defineConfig({
  testDir: "e2e",
  timeout: 180_000,
  reporter: "list",
  use: {
    baseURL,
    viewport: { width: 1280, height: 800 },
    launchOptions: { args: ["--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] },
  },
  webServer: process.env.BL_BASE_URL
    ? undefined
    : { command: "npx vite --port 5173", url: baseURL, reuseExistingServer: true, timeout: 120_000 },
});
