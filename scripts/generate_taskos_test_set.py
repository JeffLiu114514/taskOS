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
                    },
                    "schedule_block": {
                        "count": 1,
                        "title_contains": "Prepare client proposal",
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
