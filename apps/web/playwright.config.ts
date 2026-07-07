import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const appDir = fileURLToPath(new URL(".", import.meta.url));
const coreDir = fileURLToPath(new URL("../../services/core", import.meta.url));
const uvCacheDir = fileURLToPath(new URL("../../.uv-cache", import.meta.url));
const e2eDbPath = fileURLToPath(new URL(`../../.local/taskos.e2e-${Date.now()}.sqlite`, import.meta.url));
const corePython =
  process.platform === "win32"
    ? path.join(coreDir, ".venv", "Scripts", "python.exe")
    : path.join(coreDir, ".venv", "bin", "python");
const coreCommand = existsSync(corePython)
  ? `${JSON.stringify(corePython)} -m uvicorn app.main:app --host 127.0.0.1 --port 8001`
  : "uv run uvicorn app.main:app --host 127.0.0.1 --port 8001";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:4173",
  },
  webServer: [
    {
      command: coreCommand,
      cwd: coreDir,
      port: 8001,
      reuseExistingServer: false,
      env: {
        UV_CACHE_DIR: uvCacheDir,
        TASKOS_DB_PATH: e2eDbPath,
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
