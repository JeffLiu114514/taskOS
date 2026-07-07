from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path


def build_cases() -> dict:
    return {
        "suite_id": "taskos-mvp-v01-minimal-generated",
        "version": "2026-07-07",
        "generated_at": datetime.now(UTC).isoformat(),
        "cases": [
            {
                "id": "task_capture_confirm_schedule",
                "kind": "manual_work_item_flow",
                "input": {
                    "raw_text": "Prepare client proposal please finish by Friday, it should take 2 hours.",
                    "language": "en-US",
                    "source_label": "Generated Task Set",
                },
                "actions": [
                    {"type": "analyze"},
                    {
                        "type": "confirm",
                        "kind": "task",
                        "title": "Prepare client proposal",
                        "estimated_duration_min": 120,
                    },
                    {"type": "schedule_first_option"},
                ],
                "expected": {
                    "canonical_input": {
                        "connector_id": "manual",
                        "source_label": "Generated Task Set",
                        "traceability_level": "text_only",
                        "raw_snapshot_ref_prefix": "manual/",
                    },
                    "draft": {
                        "candidate_kind": "task",
                        "title_contains": "Prepare client proposal",
                        "evidence_quote_contains": "finish by Friday",
                    },
                    "work_item": {
                        "kind": "task",
                        "status_after_confirm": "backlog",
                        "status": "scheduled",
                        "title_contains": "Prepare client proposal",
                        "provenance_source": "draft_confirm",
                        "confirmed_at_present": True,
                        "source_input_ids_match_input": True,
                        "traceability_level": "text_only",
                        "traceability_language": "en-US",
                    },
                    "schedule_block": {
                        "count": 1,
                        "title_contains": "Prepare client proposal",
                        "references_confirmed_work_item": True,
                        "payload_parent_kind": "task",
                        "reason_codes_contains": [
                            "no_conflict",
                            "within_working_hours",
                            "before_deadline",
                        ],
                    },
                    "logs": {
                        "stages": [
                            "canonical_input_created",
                            "analyze",
                            "draft_created",
                            "draft_confirmed",
                            "schedule_created",
                        ]
                    },
                },
            },
            {
                "id": "event_capture_confirm_reject_schedule",
                "kind": "manual_work_item_flow",
                "input": {
                    "raw_text": "明天 15:00 和设计团队开会，讨论首页改版。",
                    "language": "zh-CN",
                    "source_label": "Generated Event Set",
                },
                "actions": [
                    {"type": "analyze"},
                    {"type": "confirm", "kind": "event", "title": "和设计团队开会"},
                    {"type": "schedule_should_fail"},
                ],
                "expected": {
                    "draft": {
                        "candidate_kind": "event",
                        "title_contains": "开会",
                        "evidence_quote_contains": "15:00",
                    },
                    "work_item": {
                        "kind": "event",
                        "status": "ready",
                        "title_contains": "开会",
                        "provenance_source": "draft_confirm",
                        "confirmed_at_present": True,
                        "source_input_ids_match_input": True,
                        "traceability_level": "text_only",
                        "traceability_language": "zh-CN",
                        "start_at_present": True,
                        "end_at_present": True,
                    },
                    "schedule_error": {
                        "status_code": 400,
                        "error_code": "not_schedulable",
                    },
                    "logs": {"stages": ["draft_confirmed"]},
                },
            },
            {
                "id": "draft_ignore_no_confirmed_item",
                "kind": "manual_work_item_flow",
                "input": {
                    "raw_text": "Please send the final budget draft by Friday.",
                    "language": "en-US",
                    "source_label": "Generated Ignore Set",
                },
                "actions": [{"type": "analyze"}, {"type": "ignore"}],
                "expected": {
                    "draft": {
                        "candidate_kind": "task",
                        "title_contains": "Please send the final budget draft",
                        "evidence_quote_contains": "final budget draft",
                    },
                    "ignored_status": "ignored",
                    "confirmed_work_item_count": 0,
                    "logs": {"stages": ["draft_ignored"]},
                },
            },
            {
                "id": "auto_generate_drafts_off_no_draft",
                "kind": "ui_capture_setting_boundary",
                "input": {
                    "raw_text": "Please send the weekly summary by tomorrow.",
                    "language": "en-US",
                    "source_label": "Generated Auto-Off Set",
                },
                "preconditions": {"automation.auto_generate_drafts": False},
                "actions": [{"type": "ui_capture"}],
                "expected": {
                    "draft_count": 0,
                    "confirmed_work_item_count": 0,
                    "schedule_block_count": 0,
                    "logs": {"stages": ["canonical_input_created"]},
                },
            },
            {
                "id": "google_calendar_auto_import_on_locked_event",
                "kind": "connector_google_calendar_flow",
                "preconditions": {
                    "connect": True,
                    "settings": {
                        "calendar.auto_import_calendar_items": True,
                        "calendar.external_events_locked_by_default": True,
                        "sources.google_calendar.primary.read_calendars": ["focus"],
                    },
                },
                "actions": [{"type": "sync_google_calendar"}],
                "expected": {
                    "input_count": 1,
                    "draft_count": 0,
                    "work_item_count": 1,
                    "input_provider_event_id": "gcal-stub-0",
                    "work_item_title": "Focus sync review",
                    "work_item_kind": "event",
                    "work_item_status": "ready",
                    "work_item_locked": True,
                    "source_label_contains": "Google Calendar / focus",
                    "deep_link_contains": "calendar.google.com",
                    "logs": {
                        "stages": [
                            "connector_polling_started",
                            "calendar_import_upserted",
                            "connector_polling_completed",
                        ]
                    },
                },
            },
            {
                "id": "google_calendar_auto_import_off_creates_review_draft",
                "kind": "connector_google_calendar_flow",
                "preconditions": {
                    "connect": True,
                    "settings": {
                        "calendar.auto_import_calendar_items": False,
                        "sources.google_calendar.primary.read_calendars": ["focus"],
                    },
                },
                "actions": [{"type": "sync_google_calendar"}],
                "expected": {
                    "input_count": 1,
                    "draft_count": 1,
                    "work_item_count": 0,
                    "input_provider_event_id": "gcal-stub-0",
                    "draft_title": "Focus sync review",
                    "draft_kind": "event",
                    "draft_status": "pending_review",
                    "source_label_contains": "Google Calendar / focus",
                    "deep_link_contains": "calendar.google.com",
                    "logs": {
                        "stages": [
                            "connector_polling_started",
                            "calendar_draft_upserted",
                            "connector_polling_completed",
                        ]
                    },
                },
            },
            {
                "id": "publish_schedule_block_requires_explicit_confirmation",
                "kind": "ui_schedule_publish_confirmation",
                "input": {
                    "raw_text": "Please publish the investor update block before Friday lunch.",
                    "language": "en-US",
                    "source_label": "Generated Publish Flow",
                },
                "preconditions": {
                    "connect_google_calendar": True,
                    "settings": {
                        "language.ui_language": "zh-CN",
                        "automation.ask_before_calendar_publish": True,
                    },
                },
                "actions": [
                    {"type": "analyze"},
                    {
                        "type": "confirm",
                        "kind": "task",
                        "title": "Investor update block",
                        "estimated_duration_min": 60,
                    },
                    {"type": "schedule_first_option"},
                    {"type": "ui_publish_schedule_block"},
                ],
                "expected": {
                    "work_item_title": "Investor update block",
                    "confirmation_required": True,
                    "publish_status": "published",
                    "calendar_id": "primary",
                    "logs": {"stages": ["calendar_publish_succeeded"]},
                },
            },
        ],
    }


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    output_dir = repo_root / ".local" / "generated-test-sets"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "taskos-mvp-minimal.json"
    output_path.write_text(
        json.dumps(build_cases(), indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    print(output_path)


if __name__ == "__main__":
    main()
