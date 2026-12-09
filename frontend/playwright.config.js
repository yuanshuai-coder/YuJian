import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 120000,
  workers: 1,
  use: {
    baseURL: process.env.HOUSE_WEB_ORIGIN || "http://127.0.0.1:18084",
    trace: "retain-on-failure",
    launchOptions: {
      executablePath: process.env.CHROME_PATH || undefined,
      args: ["--no-proxy-server"],
    },
  },
  webServer: {
    command: "npm run preview -- --port 18084",
    url: "http://127.0.0.1:18084",
    reuseExistingServer: false,
  },
});
