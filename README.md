# TaskOS

TaskOS is a local-first personal task and calendar hub built from the design and roadmap in:

- `AI_TaskOS_IMPLEMENTATION_PLAN_v0_3_CN.md`
- `AI_TaskOS_ROADMAP_v0_1_CN.md`

## Monorepo

```text
apps/
  web/          React + TypeScript UI
  desktop/      Tauri shell placeholder for v0.1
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
   make dev-core
   ```

4. In another terminal, run the web app:

   ```bash
   make dev-web
   ```

5. Open `http://127.0.0.1:5173`.

## Useful commands

- `make test-core`
- `make test-core-generated`
- `make typecheck-web`
- `make test-web`
- `make test-e2e`
- `make generate-test-set`
- `make validate-test-set`
- `make check-i18n`

## Generated test set

- Generator: `scripts/generate_taskos_test_set.py`
- Ignored output: `.local/generated-test-sets/taskos-mvp-minimal.json`
- Backend replay: `services/core/tests/test_generated_test_set.py`
- Skill: `skills/local-first-endstate-pairs/`

## Current status

- MVP implementation in progress
- v0.1 connector and desktop work follows after MVP is verified
