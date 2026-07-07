# Repo Map

Use this reference when generating or replaying end-state cases on the current TaskOS repo.

## Generator and replay points

- Generated ignored suite:
  - `.local/generated-test-sets/taskos-mvp-minimal.json`
- Generator:
  - `scripts/generate_taskos_test_set.py`
- Generated-suite replay test:
  - `services/core/tests/test_generated_test_set.py`
- API tests:
  - `services/core/tests/test_api.py`
- UI smoke:
  - `apps/web/tests/smoke.spec.ts`

## Backend routes

- Inputs:
  - `POST /inputs/manual`
  - `POST /inputs/{id}/analyze`
- Drafts:
  - `GET /drafts`
  - `POST /drafts/{id}/confirm`
  - `POST /drafts/{id}/ignore`
- Work items and schedule:
  - `GET /work-items`
  - `POST /work-items/{id}/schedule-options`
  - `POST /work-items/{id}/schedule`
- Settings/manual/connectors:
  - `GET /settings`
  - `PATCH /settings/{key}`
  - `GET /manual/index`
  - `GET /connectors/manifests`
- Preference rules:
  - `POST /preference-chat/messages`
  - `POST /rules/{id}/confirm`

## UI routes

- `/calendar`
- `/inbox`
- `/preference-chat`
- `/control-center`
