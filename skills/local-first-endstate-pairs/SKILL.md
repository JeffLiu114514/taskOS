---
name: local-first-endstate-pairs
description: Generate minimal logically correct test sets of input to expected end-state pairs for local-first stateful products, replay them against the real API or UI, and assert persisted invariants such as traceability, provenance, scheduling state, and logs. Use when smoke tests are insufficient and the product is driven by workflow transitions rather than pure rendering.
---

# Local-First End-State Pairs

Generate the smallest test set that proves distinct workflow transitions and persisted invariants. Prefer replaying against the real local API and real UI surfaces over mocks.

## Read First

1. Read the roadmap or design gates that define required invariants and release criteria.
2. Read the actual schemas, API routes, and current tests before inventing cases.
3. Read [references/taskos-state-contract.md](references/taskos-state-contract.md) and [references/repo-map.md](references/repo-map.md) when working on this repo shape.
4. If the shorthand state contract and the current roadmap or release gate disagree, prefer the version-scoped roadmap or release gate. On TaskOS v0.1 this keeps distinct cases for Google Calendar auto-import on/off and explicit calendar publish confirmation.

## Derive The State Contract

1. List persisted entities and their required fields.
2. List workflow invariants and forbidden transitions.
3. List observable surfaces:
   - API response
   - DB rows
   - logs
   - UI projection

Do not add a case unless it proves a new transition class or invariant.

## Select The Minimal Case Set

Prefer this order:

1. One happy-path task pipeline case.
2. One fixed-event case.
3. One rollback, ignore, or rejection case.
4. One connector-auth transition case when OAuth or device-local auth state is a product requirement.
5. One system-surface case for settings/manual/connectors when those are product requirements.
6. One rule or automation-activation case when automation state is persisted.

Stop when each remaining case would duplicate an already-proven invariant.

## Encode Each Case

Write each case using the schema in [references/case-file-schema.json](references/case-file-schema.json).

For each case, include:

- `id`
- `kind`
- `input`
- `actions`
- `expected`

Assert required fields and negative conditions explicitly. Avoid whole-object snapshots unless the object is tiny and stable.

## Replay Against The Real System

1. Prefer the real local API.
2. Prefer the real UI for one or two thin smoke validations, not for the full matrix.
3. Write generated outputs under `.local/` so they remain untracked.
4. Capture created IDs during replay and resolve them into final assertions.

On this repo, prefer:

- `scripts/generate_taskos_test_set.py` to emit the current ignored suite.
- `services/core/tests/test_generated_test_set.py` to replay it against the local FastAPI app.
- `services/core/tests/test_google_live_simulated_test_set.py` for the v0.1 Gmail and Google Calendar live-format simulation suite.
- `apps/web/tests/smoke.spec.ts` for thin UI confirmation.

For external provider simulations, keep the generated cases minimal and shaped like
real provider payloads. Store only synthetic data. On TaskOS v0.1, the generated
Google suite should stay at six end-state cases: one Gmail lifecycle case plus five
Google Calendar cases for OAuth defaults, auto-import on, auto-import off,
publish/unpublish, and disconnect cleanup. Use focused API tests for pagination,
idempotency, label matrices, and provider error variants.

## Validate The Case File

Run:

```bash
python skills/local-first-endstate-pairs/scripts/validate_case_file.py .local/generated-test-sets/taskos-mvp-minimal.json
python skills/local-first-endstate-pairs/scripts/validate_case_file.py .local/generated-test-sets/taskos-v01-google-live-simulated.json
```

Then replay the suite against the product.

## Use Subagents Carefully

If subagents are available, use one independent pass to propose the minimal case set from the repo state alone. Keep only cases that add distinct coverage you can justify from source artifacts.

Do not leak expected answers into the delegated prompt.

## Report

Return:

1. The minimal case list.
2. What each case proves.
3. Which current tests remain redundant or insufficient.
4. Which generated cases are stable enough to promote into tracked fixtures later.
