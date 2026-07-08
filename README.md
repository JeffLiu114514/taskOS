# TaskOS

TaskOS is a local-first personal task and calendar hub built from the design and roadmap in:

- `AI_TaskOS_IMPLEMENTATION_PLAN_v0_3_CN.md`
- `AI_TaskOS_ROADMAP_v0_1_CN.md`

## Monorepo

```text
apps/
  web/          React + TypeScript UI
  desktop/      Tauri desktop shell for the local v0.1 alpha
services/
  core/         FastAPI core service
packages/
  shared-schemas/
docs/
  manual-book/
```

## Prerequisites

- Node.js 26+
- `pnpm` 11+
- Python 3.13+
- `uv` 0.11+
- Rust 1.77.2+ for the desktop shell
- OS-specific Tauri native prerequisites for macOS, Windows, or Linux packaging

See `docs/setup.md` for platform notes, package-manager ownership, and fresh setup.

## Quick start

1. Install frontend dependencies:

   ```bash
   pnpm install
   ```

2. Sync backend dependencies:

   ```bash
   cd services/core
   uv sync
   ```

3. Run the core service:

   ```bash
   pnpm dev:core
   ```

4. In another terminal, run the web app:

   ```bash
   pnpm dev:web
   ```

5. Open `http://127.0.0.1:5173`.

## Useful commands

- `pnpm test:core`
- `pnpm test:core:generated`
- `pnpm typecheck`
- `pnpm test:web`
- `pnpm test:e2e`
- `pnpm generate:test-set`
- `pnpm validate:test-set`
- `pnpm test:google-simulated`
- `pnpm check:i18n`
- `pnpm build:desktop:macos`
- `pnpm build:desktop:windows`
- `pnpm build:desktop:linux`

## Generated test set

- Generator: `scripts/generate_taskos_test_set.py`
- Ignored output: `.local/generated-test-sets/taskos-mvp-minimal.json`
- Live Google simulated slice matrix: `.local/generated-test-sets/taskos-v01-google-live-simulated.json`
- Backend replay: `services/core/tests/test_generated_test_set.py`
- Google replay: `services/core/tests/test_google_live_simulated_test_set.py`
- Skill: `skills/local-first-endstate-pairs/`

See `docs/google-live-validation.md` for the v0.1 Google simulation scale,
evaluation loop, and the remaining real-account validation gate.

## Current status

- Local-first MVP is working end to end.
- v0.1 now includes live Gmail localhost OAuth, live Google Calendar localhost OAuth, calendar import, explicit calendar publish/unpublish, local backup/export flows, and a packaged Tauri `.app` build.
- Desktop packaging now has platform configs for macOS (`.app`, `.dmg`), Windows (NSIS, MSI), and Linux (AppImage, `.deb`, `.rpm`). macOS is locally release-verified; Windows/Linux still need native runner or VM verification.
