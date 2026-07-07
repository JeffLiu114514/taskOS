# TaskOS State Contract

Use this reference when deriving end-state assertions for TaskOS.

## Persisted entities

- `CanonicalInput`
  - Must retain `traceability`
  - Must keep normalized and raw text
- `WorkItemDraft`
  - Must retain `evidence`
  - Must not become a formal commitment until confirmed
- `ConfirmedWorkItem`
  - Must retain `provenance`
  - `kind` stays `task` or `event`
- `ScheduleBlock`
  - Must reference parent task
  - Must keep `reason_codes`
- `LogEvent`
  - Must reflect workflow transitions

## Key invariants

1. Sources do not create `ConfirmedWorkItem` directly.
2. Confirming a draft is the boundary into formal state.
3. Scheduling a task creates a `ScheduleBlock`; it does not convert the task into an event.
4. Event items must reject task scheduling APIs.
5. Ignored drafts must leave no confirmed work item behind.

## Minimal transition classes worth covering

1. Manual capture -> analyze -> confirm task -> schedule.
2. Manual capture -> analyze -> confirm event.
3. Manual capture -> analyze -> ignore.
4. Settings/manual/connectors surface fetch and mutation.
5. Preference input -> rule draft -> active rule.
