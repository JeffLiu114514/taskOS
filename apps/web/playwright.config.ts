import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";

const appDir = fileURLToPath(new URL(".", import.meta.url));
const coreDir = fileURLToPath(new URL("../../services/core", import.meta.url));
const uvCacheDir = fileURLToPath(new URL("../../.uv-cache", import.meta.url));

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:4173",
  },
  webServer: [
    {
      command: "uv run uvicorn app.main:app --host 127.0.0.1 --port 8001",
      cwd: coreDir,
      port: 8001,
      reuseExistingServer: false,
      env: {
        UV_CACHE_DIR: uvCacheDir,
        TASKOS_DB_PATH: ".local/taskos.e2e.sqlite",
      },
    },
    {
      command: "pnpm dev --host 127.0.0.1 --port 4173",
      cwd: appDir,
      port: 4173,
      reuseExistingServer: false,
      env: {
        VITE_API_BASE_URL: "http://127.0.0.1:8001",
      },
    },
  ],
});
