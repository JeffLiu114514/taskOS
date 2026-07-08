# Google Live Validation

TaskOS v0.1 has two validation layers for Google integrations:

1. Simulated live-format replay: deterministic tests with fixtures shaped like the
   real Gmail and Google Calendar REST responses.
2. Real-account validation: manual OAuth against a Google dev project and an actual
   Gmail / Google Calendar account.

The simulated layer is tracked by generator and tests, while the generated JSON stays
ignored under `.local/`.

## Generated Suite

Generate the suite:

```bash
make generate-test-set
```

Validate the file shape:

```bash
make validate-google-test-set
```

Replay the suite:

```bash
make test-google-simulated
```

Generated file:

```text
.local/generated-test-sets/taskos-v01-google-live-simulated.json
```

## Minimal v0.1 Scale

The v0.1 simulated Google suite is intentionally 6 cases:

1. Gmail OAuth lifecycle, live-format message import, review draft creation,
   secret redaction, export redaction, and disconnect.
2. Google Calendar OAuth finish and calendar selection defaults.
3. Google Calendar sync with auto-import on, creating a locked event work item.
4. Google Calendar sync with auto-import off, creating an Inbox review draft.
5. Google Calendar publish and unpublish round trip through `events.insert` and
   event delete.
6. Google Calendar disconnect and secret/calendar-list cleanup.

Do not expand this generated suite into a broad matrix for labels, calendars,
pagination, or repeated sync updates. Those belong in focused unit/API tests where
failures are easier to diagnose.

## Provider Formats Mirrored

The simulated fixtures mirror these real API boundaries:

- Gmail OAuth token exchange at `https://oauth2.googleapis.com/token`
- Gmail profile response with `emailAddress` and `historyId`
- Gmail message list response with `messages[].id` and `messages[].threadId`
- Gmail message get response with `id`, `threadId`, `internalDate`, `payload.headers`,
  and base64url `payload.parts[].body.data`
- Google Calendar `calendarList.list` response with calendar `items`
- Google Calendar `events.list` response with event `items`, `start`, and `end`
- Google Calendar `events.insert` request body with `summary`, `start.dateTime`,
  and `end.dateTime`

## Evaluation Loop

Use this loop when connector behavior changes:

```bash
make generate-test-set
make validate-google-test-set
make test-google-simulated
cd services/core
UV_CACHE_DIR=../../.uv-cache uv run pytest tests/test_api.py -k "gmail_oauth or google_calendar_oauth"
```

Then run the broader gates:

```bash
make test-core
make test-e2e
```

## Debugging Loop

When a simulated Google case fails:

1. Identify the failing boundary: OAuth, provider response parsing, settings,
   persisted state, logs, publish request shape, or redaction.
2. Open the generated case by id in
   `.local/generated-test-sets/taskos-v01-google-live-simulated.json`.
3. Compare `fixtures` against the failing provider request.
4. Inspect `/logs` or the test assertion for stages such as:
   `connector_polling_started`, `connector_polling_completed`,
   `calendar_import_upserted`, `calendar_draft_upserted`,
   `calendar_publish_succeeded`, and `calendar_unpublish_succeeded`.
5. Fix the smallest component boundary first, then replay only:

   ```bash
   make test-google-simulated
   ```

## Real-Account Gate

The simulated suite does not prove that Google accepts the local OAuth project or
that the selected account grants the required scopes. To close the v0.1 release gate,
run the app with real Google OAuth client credentials through Control Center:

1. Start core and web, or run the desktop shell.
2. Open Control Center.
3. Start live Gmail OAuth and complete browser consent.
4. Sync Gmail and verify one expected Inbox draft.
5. Start live Google Calendar OAuth and complete browser consent.
6. Sync a safe test calendar and verify import behavior.
7. Publish and unpublish a disposable schedule block with explicit confirmation.

Use a dedicated test calendar for publish validation.
