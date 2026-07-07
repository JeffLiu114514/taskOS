from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path


def build_cases() -> dict:
    return {
        "suite_id": "taskos-mvp-minimal-generated",
        "version": "2026-07-07",
        "generated_at": datetime.now(UTC).isoformat(),
        "cases": [
            {
                "id": "system_validation_v01_surfaces",
                "kind": "system_validation",
                "actions": [
                    {
                        "type": "patch_setting",
                        "key": "language.ui_language",
                        "value": "en-US",
                    },
                    {"type": "get_manual_index"},
                    {"type": "get_connector_manifests"},
                ],
                "expected": {
                    "settings_keys": [
                        "language.ui_language",
                        "language.agent_output_language",
                        "language.fixed_agent_language",
                        "language.task_title_language",
                        "automation.auto_generate_drafts",
                        "automation.require_confirmation_before_work_item",
                        "automation.require_confirmation_before_hard_constraints",
                        "automation.require_confirmation_before_dependencies",
                        "automation.auto_schedule_confirmed_tasks",
                        "automation.ask_before_schedule_block",
                        "automation.ask_before_calendar_publish",
                        "calendar.auto_import_calendar_items",
                        "calendar.external_events_locked_by_default",
                        "calendar.default_deadline_time",
                        "calendar.working_hours",
                        "privacy.raw_snapshot_retention_days",
                        "models.active_preset",
                    ],
                    "patched_setting": {
                        "key": "language.ui_language",
                        "value_json": "en-US",
                    },
                    "manual_entry_ids": [
                        "manual.getting_started",
                        "manual.settings.auto_import_calendar_items",
                        "manual.calendar.publish_to_google_calendar",
                    ],
                    "connector_ids": ["manual", "gmail", "google_calendar"],
                },
            },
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
                "actions": [
                    {"type": "analyze"},
                    {"type": "ignore"},
                ],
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
                "id": "schedule_duration_exceeds_working_hours",
                "kind": "manual_work_item_flow",
                "input": {
                    "raw_text": "Please prepare the board memo by Friday. It needs two uninterrupted hours.",
                    "language": "en-US",
                    "source_label": "Generated Schedule Constraint Set",
                },
                "preconditions": {
                    "settings": {
                        "calendar.working_hours": {
                            "timezone": "local",
                            "days": [0, 1, 2, 3, 4, 5, 6],
                            "start": "09:00",
                            "end": "10:00",
                        }
                    }
                },
                "actions": [
                    {"type": "analyze"},
                    {
                        "type": "confirm",
                        "kind": "task",
                        "title": "Prepare the board memo",
                        "estimated_duration_min": 120,
                    },
                    {"type": "schedule_should_fail"},
                ],
                "expected": {
                    "draft": {
                        "candidate_kind": "task",
                        "title_contains": "Please prepare the board memo",
                        "evidence_quote_contains": "two uninterrupted hours",
                    },
                    "work_item": {
                        "kind": "task",
                        "status": "backlog",
                        "title_contains": "Prepare the board memo",
                    },
                    "schedule_error": {
                        "status_code": 409,
                        "error_code": "schedule_duration_exceeds_working_hours",
                        "message_contains": "configured working-hours window",
                    },
                    "logs": {"stages": ["draft_confirmed", "schedule_options_unavailable"]},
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
                "id": "gmail_stub_sync_creates_draft",
                "kind": "connector_gmail_flow",
                "preconditions": {
                    "connect": True,
                    "settings": {
                        "sources.gmail.personal.include_labels": ["vip_clients"],
                        "sources.gmail.personal.fetch_thread_context": True,
                        "sources.gmail.personal.auto_generate_drafts": True,
                        "automation.auto_generate_drafts": True,
                    },
                },
                "actions": [{"type": "sync_gmail"}],
                "expected": {
                    "input_count": 1,
                    "draft_count": 1,
                    "work_item_count": 0,
                    "input_provider_event_id": "gmail-stub-0",
                    "draft_title": "Reply to Vip Clients vendor renewal",
                    "previous_messages_count": 2,
                    "logs": {
                        "stages": [
                            "connector_polling_started",
                            "gmail_input_upserted",
                            "gmail_draft_upserted",
                            "connector_polling_completed",
                        ]
                    },
                },
            },
            {
                "id": "gmail_stub_sync_input_only_when_source_auto_drafts_off",
                "kind": "connector_gmail_flow",
                "preconditions": {
                    "connect": True,
                    "settings": {
                        "sources.gmail.personal.include_labels": ["budget_follow_up"],
                        "sources.gmail.personal.fetch_thread_context": True,
                        "sources.gmail.personal.auto_generate_drafts": False,
                        "automation.auto_generate_drafts": True,
                    },
                },
                "actions": [{"type": "sync_gmail"}],
                "expected": {
                    "input_count": 1,
                    "draft_count": 0,
                    "work_item_count": 0,
                    "input_provider_event_id": "gmail-stub-0",
                    "logs": {
                        "stages": [
                            "connector_polling_started",
                            "gmail_input_upserted",
                            "connector_polling_completed",
                        ]
                    },
                },
            },
            {
                "id": "gmail_oauth_sync_disconnect_clears_secret",
                "kind": "connector_gmail_oauth_flow",
                "actions": [
                    {
                        "type": "start_gmail_oauth",
                        "client_id": "gmail-client-id",
                        "client_secret": "gmail-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {"type": "finish_gmail_oauth", "code": "auth-code-1"},
                    {"type": "sync_gmail"},
                    {"type": "export_data"},
                    {"type": "disconnect_gmail"},
                ],
                "expected": {
                    "auth_state_after_finish": "oauth_connected",
                    "auth_state_after_disconnect": "disconnected",
                    "session_status_after_finish": "connected",
                    "account_email": "owner@example.com",
                    "oauth_client_id": "gmail-client-id",
                    "secret_ref_backend": "memory",
                    "input_count": 1,
                    "draft_count": 1,
                    "work_item_count": 0,
                    "input_provider_event_id": "msg-1",
                    "draft_title": "Review Gmail: Q3 recap",
                    "previous_messages_count": 1,
                    "sensitive_strings": [
                        "ya29.access-token",
                        "1//refresh-token",
                        "gmail-client-secret",
                    ],
                    "logs": {
                        "stages": [
                            "connector_polling_started",
                            "gmail_input_upserted",
                            "gmail_draft_upserted",
                            "connector_polling_completed",
                            "connector_auth_disconnected",
                        ]
                    },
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
                "id": "data_export_import_restores_snapshot_state",
                "kind": "data_sync_flow",
                "input": {
                    "raw_text": "Prepare the release checklist by Friday, it should take 1 hour.",
                    "language": "en-US",
                    "source_label": "Generated Data Sync Set",
                },
                "actions": [
                    {"type": "analyze"},
                    {
                        "type": "confirm",
                        "kind": "task",
                        "title": "Prepare the release checklist",
                        "estimated_duration_min": 60,
                    },
                    {"type": "schedule_first_option"},
                    {
                        "type": "patch_setting",
                        "key": "language.ui_language",
                        "value": "en-US",
                    },
                    {"type": "export_data"},
                    {
                        "type": "patch_setting",
                        "key": "language.ui_language",
                        "value": "zh-CN",
                    },
                    {"type": "unschedule_first_block"},
                    {"type": "import_export_bundle"},
                ],
                "expected": {
                    "setting_key": "language.ui_language",
                    "setting_value": "en-US",
                    "schedule_block_count": 1,
                    "work_item_status": "scheduled",
                    "counts": {
                        "confirmed_work_items": 1,
                        "schedule_blocks": 1,
                    },
                    "logs": {
                        "stages": [
                            "canonical_input_created",
                            "draft_created",
                            "draft_confirmed",
                            "schedule_created",
                        ]
                    },
                },
            },
            {
                "id": "preference_rule_activation",
                "kind": "preference_rule_flow",
                "input": {"text": "上午 9 到 11 点留给 deep work，不要排会议。"},
                "actions": [
                    {"type": "send_preference"},
                    {"type": "confirm_rule"},
                    {"type": "list_active_rules"},
                ],
                "expected": {
                    "rule_kind": "energy_window",
                    "active_rule_count": 1,
                    "logs": {"stages": ["preference_chat"]},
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
