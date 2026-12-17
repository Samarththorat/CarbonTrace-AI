import { randomBytes } from "node:crypto";
import { resolve } from "node:path";
import { defineConfig } from "@playwright/test";

const frontendDirectory = process.cwd();
const backendDirectory = resolve(frontendDirectory, "../backend");
const python = process.env.CARBONTRACE_E2E_PYTHON || "python";
const backendPort = process.env.CARBONTRACE_E2E_BACKEND_PORT || "18001";
const frontendPort = process.env.CARBONTRACE_E2E_FRONTEND_PORT || "5173";
const frontendOrigin = `http://127.0.0.1:${frontendPort}`;

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 12_000 },
  reporter: "list",
  use: {
    baseURL: frontendOrigin,
    browserName: "chromium",
    headless: true,
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: `${python} -m uvicorn e2e_memory_app:app --app-dir tests --host 127.0.0.1 --port ${backendPort}`,
      cwd: backendDirectory,
      url: `http://127.0.0.1:${backendPort}/api/health`,
      env: {
        ENVIRONMENT: "development",
        SECRET_KEY: randomBytes(32).toString("hex"),
        MONGODB_URI: "mongodb://127.0.0.1:27091/carbontrace_e2e_test",
        MONGODB_DB: "carbontrace_e2e_test",
        CORS_ORIGINS: frontendOrigin,
        GEMINI_API_KEY: "",
        GEMINI_DATA_SHARING_ENABLED: "false",
        TRUSTED_PROXY_IPS: "",
      },
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${frontendPort} --strictPort`,
      cwd: frontendDirectory,
      url: frontendOrigin,
      env: {
        VITE_API_PROXY_TARGET: `http://127.0.0.1:${backendPort}`,
      },
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
