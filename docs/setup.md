# TaskOS Setup

This repo is managed as a local-first monorepo with separate package managers for
JavaScript, Python, and the Tauri shell.

## Supported Platforms

Current verified target:

- macOS for the packaged desktop app (`TaskOS.app`)

Expected but not yet release-verified:

- Windows and Linux for the web + FastAPI development stack
- Windows and Linux Tauri builds after platform-specific packaging checks

Important caveat: live OAuth secrets use the macOS Keychain on macOS. On non-macOS
systems the current secret store falls back to memory storage, so live Google OAuth
credentials are not durable across process restarts yet.

## Required Toolchain

- Node.js `26` (`.node-version`)
- pnpm `11.10.0` (`package.json#packageManager`)
- Python `>=3.13` (`.python-version`, `services/core/pyproject.toml`)
- uv `0.11+`
- Rust `1.77.2+` for Tauri (`apps/desktop/src-tauri/Cargo.toml`)

Recommended package ownership:

- `pnpm` owns the web, desktop package scripts, and workspace lockfile.
- `uv` owns the FastAPI service dependencies and virtual environment.
- `cargo` owns the Tauri Rust shell.

## Fresh Setup

```bash
corepack enable
corepack prepare pnpm@11.10.0 --activate
pnpm install --frozen-lockfile
cd services/core
uv sync
cd ../..
```

Copy `.env.example` to `.env` only when local overrides are needed. The app runs
without a `.env` file in normal development.

## Run Locally

```bash
make dev-core
make dev-web
```

Open `http://127.0.0.1:5173`.

For the desktop shell:

```bash
make dev-desktop
```

For a packaged macOS app:

```bash
make build-desktop
```

The bundle includes `services/core/.venv`, so run `uv sync` before packaging.

## Validation Commands

```bash
make test-core
make test-core-generated
make test-google-simulated
make typecheck-web
make test-web
make test-e2e
make check-i18n
```

## Local Data

Development data defaults to `.local/taskos.dev.sqlite`.

Production desktop data defaults by OS:

- macOS: `~/Library/Application Support/TaskOS/taskos.sqlite`
- Windows: `%APPDATA%/TaskOS/taskos.sqlite`
- Linux: `~/.local/share/taskos/taskos.sqlite`

Use `TASKOS_DB_PATH` or `TASKOS_VAULT_DIR` for explicit local overrides.
