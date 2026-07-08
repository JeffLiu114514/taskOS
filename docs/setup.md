# TaskOS Setup

This repo is managed as a local-first monorepo with separate package managers for
JavaScript, Python, and the Tauri shell.

## Supported Platforms

TaskOS targets the three major desktop operating systems:

- macOS
- Windows
- Linux

Current release verification status:

- macOS packaged app is locally verified.
- Windows and Linux package configs are present and must be verified on native
  Windows/Linux runners or VMs before a release is marked verified for those OSes.

Live OAuth secrets are durable on all target OSes:

- macOS: Keychain
- Windows: Credential Manager through Python `keyring`
- Linux: Secret Service through Python `keyring`; install and unlock a backend
  such as GNOME Keyring or KWallet before live OAuth validation.

## Required Toolchain

- Node.js `26` (`.node-version`)
- pnpm `11.10.0` (`package.json#packageManager`)
- Python `>=3.13` (`.python-version`, `services/core/pyproject.toml`)
- uv `0.11+`
- Rust `1.77.2+` for Tauri (`apps/desktop/src-tauri/Cargo.toml`)

Tauri native prerequisites are OS-specific:

- macOS: Xcode Command Line Tools.
- Windows: Microsoft C++ Build Tools and Microsoft Edge WebView2 Runtime.
- Linux: WebKitGTK 4.1, build essentials, OpenSSL, appindicator, librsvg, and
  distribution packaging tools for the selected bundle type.

Recommended package ownership:

- `pnpm` owns the web, desktop package scripts, and workspace lockfile.
- `uv` owns the FastAPI service dependencies and virtual environment.
- `cargo` owns the Tauri Rust shell.
- Top-level `pnpm` scripts are the canonical cross-OS commands. `make` targets are
  convenience wrappers for systems where POSIX make is already installed.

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
pnpm dev:core
pnpm dev:web
```

Open `http://127.0.0.1:5173`.

For the desktop shell:

```bash
pnpm dev:desktop
```

For a packaged macOS app:

```bash
pnpm build:desktop:macos
```

For native package verification on each OS:

```bash
pnpm build:desktop:macos
pnpm build:desktop:windows
pnpm build:desktop:linux
```

Expected desktop artifacts:

- macOS: `.app`, `.dmg`
- Windows: NSIS `.exe`, MSI `.msi`
- Linux: AppImage, `.deb`, `.rpm`

Build each native installer on its target OS runner or VM. The bundle includes
`services/core/.venv`, so run `uv sync` on that same target OS/architecture
before packaging. Do not copy a virtual environment built on another OS into a
desktop bundle.

## Validation Commands

```bash
pnpm test:core
pnpm test:core:generated
pnpm test:google-simulated
pnpm typecheck
pnpm test:web
pnpm test:e2e
pnpm check:i18n
```

## Local Data

Development data defaults to `.local/taskos.dev.sqlite`.

Production desktop data defaults by OS:

- macOS: `~/Library/Application Support/TaskOS/taskos.sqlite`
- Windows: `%APPDATA%/TaskOS/taskos.sqlite`
- Linux: `~/.local/share/taskos/taskos.sqlite`

Precedence is explicit override first, then production app-data defaults, then the
repo-local dev default:

1. `TASKOS_DB_PATH`
2. `TASKOS_VAULT_DIR`
3. packaged app-data directory for the current OS
4. `.local/taskos.dev.sqlite` in development
