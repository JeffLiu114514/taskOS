from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from pathlib import Path


def encode_gmail_body(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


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
                    "raw_text": (
                        "Prepare client proposal please finish by Friday, "
                        "it should take 2 hours."
                    ),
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


def build_google_live_simulated_cases() -> dict:
    gmail_message_body = "Please send the Q3 recap by Friday."
    gmail_thread_body = "Initial request for the Q3 recap."
    oauth_gmail = {
        "authorization_code_token": {
            "access_token": "ya29.access-token",
            "refresh_token": "1//refresh-token",
            "expires_in": 3600,
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
            "token_type": "Bearer",
        },
        "refresh_token": {
            "access_token": "ya29.refreshed-access-token",
            "expires_in": 3600,
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
            "token_type": "Bearer",
        },
    }
    oauth_calendar = {
        "authorization_code_token": {
            "access_token": "ya29.gcal-access",
            "refresh_token": "1//gcal-refresh",
            "expires_in": 3600,
            "scope": (
                "https://www.googleapis.com/auth/calendar.readonly "
                "https://www.googleapis.com/auth/calendar.events"
            ),
            "token_type": "Bearer",
        },
        "refresh_token": {
            "access_token": "ya29.gcal-refreshed",
            "expires_in": 3600,
            "scope": (
                "https://www.googleapis.com/auth/calendar.readonly "
                "https://www.googleapis.com/auth/calendar.events"
            ),
            "token_type": "Bearer",
        },
    }
    gmail_fixtures = {
        "profile": {
            "emailAddress": "owner@example.com",
            "messagesTotal": 42,
            "threadsTotal": 24,
            "historyId": "9001",
        },
        "messages_list": {
            "messages": [{"id": "msg-1", "threadId": "thread-1"}],
            "resultSizeEstimate": 1,
        },
        "messages_get": {
            "msg-1": {
                "id": "msg-1",
                "threadId": "thread-1",
                "historyId": "9002",
                "internalDate": "1783453200000",
                "labelIds": ["INBOX", "IMPORTANT"],
                "snippet": gmail_message_body,
                "payload": {
                    "mimeType": "multipart/alternative",
                    "headers": [
                        {"name": "Subject", "value": "Q3 recap"},
                        {"name": "From", "value": "Alex Example <alex@example.com>"},
                        {"name": "Date", "value": "Tue, 07 Jul 2026 10:00:00 -0700"},
                    ],
                    "parts": [
                        {
                            "mimeType": "text/plain",
                            "body": {"data": encode_gmail_body(gmail_message_body)},
                        }
                    ],
                },
            }
        },
        "threads_get": {
            "thread-1": {
                "messages": [
                    {
                        "id": "msg-0",
                        "snippet": gmail_thread_body,
                        "payload": {
                            "headers": [
                                {
                                    "name": "From",
                                    "value": "Alex Example <alex@example.com>",
                                }
                            ],
                            "parts": [
                                {
                                    "mimeType": "text/plain",
                                    "body": {"data": encode_gmail_body(gmail_thread_body)},
                                }
                            ],
                        },
                    },
                    {
                        "id": "msg-1",
                        "snippet": gmail_message_body,
                        "payload": {
                            "headers": [
                                {
                                    "name": "From",
                                    "value": "Alex Example <alex@example.com>",
                                }
                            ]
                        },
                    },
                ]
            }
        },
    }
    calendar_list = {
        "items": [
            {
                "id": "owner@example.com",
                "summary": "owner@example.com",
                "primary": True,
                "accessRole": "owner",
            },
            {
                "id": "alpha",
                "summary": "Alpha",
                "primary": False,
                "accessRole": "owner",
            },
            {
                "id": "team@group.calendar.google.com",
                "summary": "Team",
                "primary": False,
                "accessRole": "writer",
            },
        ]
    }
    alpha_event = {
        "id": "evt-1",
        "summary": "Alpha sync review",
        "description": "Imported from the live alpha calendar.",
        "status": "confirmed",
        "etag": '"etag-alpha-1"',
        "htmlLink": "https://calendar.google.com/calendar/u/0/r/eventedit/evt-1",
        "start": {"dateTime": "2026-07-08T10:00:00-07:00"},
        "end": {"dateTime": "2026-07-08T11:00:00-07:00"},
    }
    calendar_fixtures = {
        "calendar_list": calendar_list,
        "events_by_calendar": {"alpha": {"items": [alpha_event]}},
        "insert_response": {
            "id": "live-evt-123",
            "etag": '"etag-live-123"',
            "htmlLink": "https://calendar.google.com/calendar/u/0/r/eventedit/live-evt-123",
        },
    }

    return {
        "suite_id": "taskos-v01-google-live-simulated",
        "version": "2026-07-07",
        "generated_at": datetime.now(UTC).isoformat(),
        "source_docs": [
            {
                "name": "Gmail users.messages.list",
                "url": "https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list",
            },
            {
                "name": "Gmail Message resource",
                "url": "https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages",
            },
            {
                "name": "Gmail users.getProfile",
                "url": "https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/getProfile",
            },
            {
                "name": "Google Calendar events.list",
                "url": "https://developers.google.com/workspace/calendar/api/v3/reference/events/list",
            },
            {
                "name": "Google Calendar events resource",
                "url": "https://developers.google.com/workspace/calendar/api/v3/reference/events",
            },
            {
                "name": "Google Calendar events.insert",
                "url": "https://developers.google.com/workspace/calendar/api/v3/reference/events/insert",
            },
            {
                "name": "OAuth 2.0 for iOS & Desktop Apps",
                "url": "https://developers.google.com/identity/protocols/oauth2/native-app",
            },
        ],
        "scale": {
            "case_count": 6,
            "component_boundaries": [
                "localhost_oauth",
                "secret_storage_redaction",
                "gmail_profile_list_get_thread",
                "gmail_draft_import",
                "google_calendar_calendar_list",
                "google_calendar_event_import_auto_on",
                "google_calendar_event_import_auto_off",
                "google_calendar_publish_unpublish",
            ],
        },
        "cases": [
            {
                "id": "gmail_live_lifecycle_import_redaction_disconnect",
                "kind": "gmail_live_simulation_flow",
                "fixtures": {"oauth": oauth_gmail, "gmail": gmail_fixtures},
                "actions": [
                    {
                        "type": "oauth_start",
                        "connector": "gmail",
                        "client_id": "gmail-client-id",
                        "client_secret": "gmail-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {"type": "oauth_finish", "connector": "gmail", "code": "auth-code-1"},
                    {"type": "sync", "instance_id": "gmail:personal"},
                    {"type": "export_data"},
                    {"type": "disconnect", "connector": "gmail"},
                ],
                "expected": {
                    "auth_state": "disconnected",
                    "account_email": "",
                    "secret_ref": None,
                    "input_count": 1,
                    "draft_count": 1,
                    "provider_message_id": "msg-1",
                    "draft_title": "Review Gmail: Q3 recap",
                    "previous_messages_count": 1,
                    "sensitive_strings": ["ya29.access-token", "1//refresh-token"],
                },
            },
            {
                "id": "gcal_oauth_finish_populates_calendar_selection",
                "kind": "google_calendar_live_simulation_flow",
                "fixtures": {"oauth": oauth_calendar, "google_calendar": calendar_fixtures},
                "actions": [
                    {
                        "type": "oauth_start",
                        "connector": "google_calendar",
                        "client_id": "gcal-client-id",
                        "client_secret": "gcal-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {
                        "type": "oauth_finish",
                        "connector": "google_calendar",
                        "code": "auth-code-1",
                    },
                ],
                "expected": {
                    "auth_state": "oauth_connected",
                    "account_email": "owner@example.com",
                    "available_calendar_ids": [
                        "owner@example.com",
                        "alpha",
                        "team@group.calendar.google.com",
                    ],
                    "read_calendars": ["owner@example.com"],
                    "default_write_calendar": "owner@example.com",
                    "sensitive_strings": ["ya29.gcal-access", "1//gcal-refresh"],
                },
            },
            {
                "id": "gcal_sync_auto_import_on_creates_locked_event",
                "kind": "google_calendar_live_simulation_flow",
                "fixtures": {"oauth": oauth_calendar, "google_calendar": calendar_fixtures},
                "preconditions": {
                    "settings": {
                        "calendar.auto_import_calendar_items": True,
                        "calendar.external_events_locked_by_default": True,
                        "sources.google_calendar.primary.read_calendars": ["alpha"],
                    }
                },
                "actions": [
                    {
                        "type": "oauth_start",
                        "connector": "google_calendar",
                        "client_id": "gcal-client-id",
                        "client_secret": "gcal-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {
                        "type": "oauth_finish",
                        "connector": "google_calendar",
                        "code": "auth-code-1",
                    },
                    {"type": "sync", "instance_id": "google_calendar:primary"},
                ],
                "expected": {
                    "input_count": 1,
                    "work_item_count": 1,
                    "draft_count": 0,
                    "work_item": {
                        "kind": "event",
                        "title": "Alpha sync review",
                        "locked": True,
                        "provider_event_id": "evt-1",
                        "calendar_id": "alpha",
                        "source_label_contains": "Google Calendar / alpha",
                    },
                },
            },
            {
                "id": "gcal_sync_auto_import_off_creates_review_draft",
                "kind": "google_calendar_live_simulation_flow",
                "fixtures": {"oauth": oauth_calendar, "google_calendar": calendar_fixtures},
                "preconditions": {
                    "settings": {
                        "calendar.auto_import_calendar_items": False,
                        "sources.google_calendar.primary.read_calendars": ["alpha"],
                    }
                },
                "actions": [
                    {
                        "type": "oauth_start",
                        "connector": "google_calendar",
                        "client_id": "gcal-client-id",
                        "client_secret": "gcal-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {
                        "type": "oauth_finish",
                        "connector": "google_calendar",
                        "code": "auth-code-1",
                    },
                    {"type": "sync", "instance_id": "google_calendar:primary"},
                ],
                "expected": {
                    "input_count": 1,
                    "work_item_count": 0,
                    "draft_count": 1,
                    "draft": {
                        "candidate_kind": "event",
                        "title": "Alpha sync review",
                        "provider_event_id": "evt-1",
                        "calendar_id": "alpha",
                        "source_label_contains": "Google Calendar / alpha",
                    },
                },
            },
            {
                "id": "gcal_publish_unpublish_round_trip",
                "kind": "google_calendar_live_publish_flow",
                "fixtures": {"oauth": oauth_calendar, "google_calendar": calendar_fixtures},
                "preconditions": {
                    "settings": {
                        "automation.ask_before_calendar_publish": True,
                        "sources.google_calendar.primary.default_write_calendar": (
                            "team@group.calendar.google.com"
                        ),
                    }
                },
                "input": {
                    "raw_text": "Please block 2 hours tomorrow morning for roadmap cleanup.",
                    "language": "en-US",
                    "source_label": "Generated Live Publish Set",
                },
                "actions": [
                    {
                        "type": "oauth_start",
                        "connector": "google_calendar",
                        "client_id": "gcal-client-id",
                        "client_secret": "gcal-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {
                        "type": "oauth_finish",
                        "connector": "google_calendar",
                        "code": "auth-code-1",
                    },
                    {"type": "analyze"},
                    {
                        "type": "confirm",
                        "kind": "task",
                        "title": "Roadmap cleanup",
                        "estimated_duration_min": 120,
                    },
                    {"type": "schedule_first_option"},
                    {"type": "publish_schedule_block"},
                    {"type": "unpublish_schedule_block"},
                ],
                "expected": {
                    "published_mode": "oauth_live",
                    "published_calendar_id": "team@group.calendar.google.com",
                    "published_external_event_id": "live-evt-123",
                    "insert_payload": {
                        "summary": "Roadmap cleanup",
                        "has_start_date_time": True,
                        "has_end_date_time": True,
                    },
                    "deleted_event": {
                        "calendar_id": "team@group.calendar.google.com",
                        "event_id": "live-evt-123",
                    },
                    "after_unpublish_payload": {"parent_kind": "task"},
                },
            },
            {
                "id": "gcal_disconnect_clears_secret_state",
                "kind": "google_calendar_live_simulation_flow",
                "fixtures": {"oauth": oauth_calendar, "google_calendar": calendar_fixtures},
                "actions": [
                    {
                        "type": "oauth_start",
                        "connector": "google_calendar",
                        "client_id": "gcal-client-id",
                        "client_secret": "gcal-client-secret",
                        "login_hint": "owner@example.com",
                    },
                    {
                        "type": "oauth_finish",
                        "connector": "google_calendar",
                        "code": "auth-code-1",
                    },
                    {"type": "disconnect", "connector": "google_calendar"},
                ],
                "expected": {
                    "auth_state": "disconnected",
                    "account_email": "",
                    "secret_ref": None,
                    "available_calendars": [],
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

    google_output_path = output_dir / "taskos-v01-google-live-simulated.json"
    google_output_path.write_text(
        json.dumps(build_google_live_simulated_cases(), indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    print(google_output_path)


if __name__ == "__main__":
    main()
