# TaskOS Current Context

Generated: 2026-07-08, America/Los_Angeles

## Repository

- Local path: `/Users/junfei-liu-2026/Desktop/taskOS`
- Git branch: `main`
- Remote: `git@github.com:JeffLiu114514/taskOS.git`
- Latest pushed commit: `bfd5216 Add cross-platform desktop packaging support`
- Recent commits:
  - `bfd5216 Add cross-platform desktop packaging support`
  - `909efc3 Add Google live simulation validation`
  - `7c0213f Preserve source labels in mock inbox flow`
  - `00cae06 Polish source detail layout and zh copy`
  - `797de53 Polish v0.1 control center and validation`

## Project State

TaskOS is a local-first personal task and calendar hub. The repo currently has:

- React + TypeScript web UI in `apps/web`
- Tauri desktop shell in `apps/desktop`
- FastAPI core service in `services/core`
- Generated end-state test-set workflow under `scripts/`, `skills/`, and ignored `.local/generated-test-sets/`
- Design and roadmap sources:
  - `AI_TaskOS_IMPLEMENTATION_PLAN_v0_3_CN.md`
  - `AI_TaskOS_ROADMAP_v0_1_CN.md`

MVP is functionally complete for the local-first vertical slice. v0.1 has live Gmail and Google Calendar simulated validation, calendar import, explicit publish/unpublish, backup/export, model settings, manual book entries, and a Tauri macOS package path.

## Package Management

Canonical cross-OS entrypoints are top-level `pnpm` scripts. `make` targets remain convenience wrappers only.

- Node/pnpm: `pnpm@11.10.0`
- Python dependencies: `uv`, with repo-local cache via `uv --cache-dir ../../.uv-cache`
- Tauri/Rust: `cargo` through the Tauri CLI
- Python runtime: `>=3.13`
- Rust minimum in Tauri manifest: `1.77.2`

Useful commands:

```bash
pnpm dev:core
pnpm dev:web
pnpm dev:desktop
pnpm test:core
pnpm test:core:generated
pnpm test:web
pnpm typecheck
pnpm check:i18n
pnpm validate:test-set
pnpm build:desktop:macos
pnpm build:desktop:windows
pnpm build:desktop:linux
```

## Latest Cross-OS Work

Commit `bfd5216` added the three-OS desktop baseline:

- `apps/desktop/src-tauri/tauri.macos.conf.json`
  - Builds `.app` and `.dmg`
- `apps/desktop/src-tauri/tauri.windows.conf.json`
  - Builds NSIS and MSI
- `apps/desktop/src-tauri/tauri.linux.conf.json`
  - Builds AppImage, `.deb`, and `.rpm`
- `apps/desktop/src-tauri/tauri.conf.json`
  - Uses neutral `"targets": "all"` with platform-specific overrides

The backend secret store now uses durable OS credential storage on all target OSes:

- macOS: existing Keychain implementation
- Windows: Python `keyring`, backed by Credential Manager
- Linux: Python `keyring`, backed by Secret Service such as GNOME Keyring or KWallet
- pytest still uses `MemorySecretStore`

New dependency:

- `keyring>=25.6.0` in `services/core/pyproject.toml`

New tests:

- `services/core/tests/test_secret_store.py`

## Documentation Updates

The design and roadmap now explicitly require all product stacks to stay compatible across macOS, Windows, and Linux before they become required paths.

Key updated areas:

- Tauri packaging and native prerequisites
- OS credential-store terminology
- Bundled Python `.venv` cannot be copied across OSes
- Local vault path precedence
- Windows/Linux native runner verification gates
- LAN hub discovery, firewall, mDNS, and client credential storage requirements
- Notification backends and fallbacks
- SQLCipher, OR-Tools, and model-runtime compatibility matrix requirements
- Export/import/debug bundle path handling

## Latest Validation

Passed locally on macOS:

```bash
pnpm test:core
pnpm test:core:generated
pnpm test:web
pnpm typecheck
pnpm check:i18n
pnpm validate:test-set
cd services/core && uv --cache-dir ../../.uv-cache run ruff check app/security/secret_store.py tests/test_secret_store.py
pnpm --filter @taskos/desktop tauri build --debug --no-bundle
git diff --check
```

Observed but not addressed in the latest work:

- Backend tests emit existing `datetime.utcnow()` deprecation warnings.
- Full repo-wide Python lint should not be treated as newly verified; the latest scoped ruff check only covered the changed secret-store files.

## Current Blockers And Gaps

- Windows and Linux Tauri packaging is configured but not release-verified. It needs native Windows/Linux runner or VM build plus launch smoke.
- Real live Google validation still needs a real account, OAuth client credentials, and the OAuth callback flow exercised outside the simulated suite.
- UI refinement still needs visual inspection. Codex can inspect the local web UI through the in-app browser or screenshots; Windows/Linux native UI requires screenshots, a VM, or a remote visual surface.
- Desktop bundles include `services/core/.venv`, so each target OS/architecture must run `uv sync` locally before packaging.
- v0.2 LAN Hub requires OS-specific decisions for mDNS/Bonjour fallback, firewall prompts, TLS/self-signed policy, multi-NIC selection, and client credential storage.

## Suggested Next Steps

1. Add CI or manual runner scripts for macOS, Windows, and Linux:
   - install Node/pnpm, Python/uv, Rust/Tauri prerequisites
   - run `pnpm install --frozen-lockfile`
   - run `uv sync` in `services/core`
   - run `pnpm test:core`, `pnpm typecheck`, `pnpm test:web`
   - run platform-specific desktop build and launch smoke
2. Release-verify Windows and Linux packages.
3. Exercise real Google OAuth with a real test account.
4. Inspect the web UI through Codex in-app browser and refine layout/interaction issues.
5. Start v0.2 with LAN Personal Hub and device pairing, while preserving the new three-OS compatibility gates.
