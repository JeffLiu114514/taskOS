from __future__ import annotations

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
from urllib.parse import parse_qsl, unquote

import httpx
from fastapi.testclient import TestClient

from app.ai.schemas import OllamaHealthStatus
from app.connectors.service import ensure_connector_instances
from app.core.errors import TaskOSError
from app.db.models import (
    ActiveRuleModel,
    CanonicalInputModel,
    ConfirmedWorkItemModel,
    ConnectorInstanceModel,
    LogEventModel,
    ManualBookEntryModel,
    PreferenceMessageModel,
    RuleDraftModel,
    ScheduleBlockModel,
    SettingModel,
    WorkItemDraftModel,
)
from app.db.session import SessionLocal, init_db
from app.main import app
from app.security.secret_store import SecretReference, get_secret_store, reset_secret_store


def reset_db() -> None:
    init_db()
    reset_secret_store()
    with SessionLocal() as db:
        for model in (
            ScheduleBlockModel,
            ConfirmedWorkItemModel,
            WorkItemDraftModel,
            CanonicalInputModel,
            LogEventModel,
            SettingModel,
            ManualBookEntryModel,
            PreferenceMessageModel,
            RuleDraftModel,
            ActiveRuleModel,
            ConnectorInstanceModel,
        ):
            db.query(model).delete()
        db.commit()


def encode_gmail_body(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def install_gmail_mock_transport(monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth_header = request.headers.get("Authorization")

        if request.method == "POST" and request.url.host == "oauth2.googleapis.com":
            form = dict(parse_qsl(request.content.decode()))
            grant_type = form.get("grant_type")
            if grant_type == "authorization_code":
                assert form.get("code") == "auth-code-1"
                assert form.get("client_id") == "gmail-client-id"
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.access-token",
                        "refresh_token": "1//refresh-token",
                        "expires_in": 3600,
                        "scope": "https://www.googleapis.com/auth/gmail.readonly",
                        "token_type": "Bearer",
                    },
                    request=request,
                )
            if grant_type == "refresh_token":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.refreshed-access-token",
                        "expires_in": 3600,
                        "scope": "https://www.googleapis.com/auth/gmail.readonly",
                        "token_type": "Bearer",
                    },
                    request=request,
                )

        if request.method == "GET" and path == "/gmail/v1/users/me/profile":
            assert auth_header in {
                "Bearer ya29.access-token",
                "Bearer ya29.refreshed-access-token",
            }
            return httpx.Response(
                200,
                json={"emailAddress": "owner@example.com", "historyId": "9001"},
                request=request,
            )

        if request.method == "GET" and path == "/gmail/v1/users/me/messages":
            return httpx.Response(
                200,
                json={"messages": [{"id": "msg-1", "threadId": "thread-1"}]},
                request=request,
            )

        if request.method == "GET" and path == "/gmail/v1/users/me/messages/msg-1":
            return httpx.Response(
                200,
                json={
                    "id": "msg-1",
                    "threadId": "thread-1",
                    "historyId": "9002",
                    "internalDate": "1783453200000",
                    "labelIds": ["INBOX", "IMPORTANT"],
                    "snippet": "Please send the Q3 recap by Friday.",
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
                                "body": {
                                    "data": encode_gmail_body(
                                        "Please send the Q3 recap by Friday."
                                    )
                                },
                            }
                        ],
                    },
                },
                request=request,
            )

        if request.method == "GET" and path == "/gmail/v1/users/me/threads/thread-1":
            return httpx.Response(
                200,
                json={
                    "messages": [
                        {
                            "id": "msg-0",
                            "snippet": "Initial request for the Q3 recap.",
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
                                        "body": {
                                            "data": encode_gmail_body(
                                                "Initial request for the Q3 recap."
                                            )
                                        },
                                    }
                                ],
                            },
                        },
                        {
                            "id": "msg-1",
                            "snippet": "Please send the Q3 recap by Friday.",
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
                },
                request=request,
            )

        raise AssertionError(f"Unexpected Gmail mock request: {request.method} {request.url}")

    monkeypatch.setattr(
        "app.connectors.service._gmail_http_client",
        lambda timeout=20.0: httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout),
    )


def install_google_calendar_mock_transport(monkeypatch) -> dict[str, list[dict[str, object]]]:
    state: dict[str, list[dict[str, object]]] = {
        "insert_payloads": [],
        "deleted_events": [],
    }
    calendars = [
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

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth_header = request.headers.get("Authorization")

        if request.method == "POST" and request.url.host == "oauth2.googleapis.com":
            form = dict(parse_qsl(request.content.decode()))
            grant_type = form.get("grant_type")
            if grant_type == "authorization_code":
                assert form.get("code") == "auth-code-1"
                assert form.get("client_id") == "gcal-client-id"
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.gcal-access",
                        "refresh_token": "1//gcal-refresh",
                        "expires_in": 3600,
                        "scope": (
                            "https://www.googleapis.com/auth/calendar.readonly "
                            "https://www.googleapis.com/auth/calendar.events"
                        ),
                        "token_type": "Bearer",
                    },
                    request=request,
                )
            if grant_type == "refresh_token":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.gcal-refreshed",
                        "expires_in": 3600,
                        "scope": (
                            "https://www.googleapis.com/auth/calendar.readonly "
                            "https://www.googleapis.com/auth/calendar.events"
                        ),
                        "token_type": "Bearer",
                    },
                    request=request,
                )

        if request.method == "GET" and path == "/calendar/v3/users/me/calendarList":
            assert auth_header in {
                "Bearer ya29.gcal-access",
                "Bearer ya29.gcal-refreshed",
            }
            return httpx.Response(200, json={"items": calendars}, request=request)

        if "/calendar/v3/calendars/" in path and "/events" in path:
            encoded = path.split("/calendar/v3/calendars/", 1)[1]
            calendar_segment, event_suffix = encoded.split("/events", 1)
            calendar_id = unquote(calendar_segment)

            if request.method == "GET" and event_suffix == "":
                if calendar_id == "alpha":
                    return httpx.Response(
                        200,
                        json={
                            "items": [
                                {
                                    "id": "evt-1",
                                    "summary": "Alpha sync review",
                                    "description": "Imported from the live alpha calendar.",
                                    "status": "confirmed",
                                    "etag": "\"etag-alpha-1\"",
                                    "htmlLink": "https://calendar.google.com/calendar/u/0/r/eventedit/evt-1",
                                    "start": {"dateTime": "2026-07-08T10:00:00-07:00"},
                                    "end": {"dateTime": "2026-07-08T11:00:00-07:00"},
                                }
                            ]
                        },
                        request=request,
                    )
                return httpx.Response(200, json={"items": []}, request=request)

            if request.method == "POST" and event_suffix == "":
                payload = json.loads(request.content.decode() or "{}")
                state["insert_payloads"].append(
                    {"calendar_id": calendar_id, "payload": payload}
                )
                return httpx.Response(
                    200,
                    json={
                        "id": "live-evt-123",
                        "etag": "\"etag-live-123\"",
                        "htmlLink": (
                            "https://calendar.google.com/calendar/u/0/r/eventedit/live-evt-123"
                        ),
                    },
                    request=request,
                )

            if request.method == "DELETE" and event_suffix.startswith("/"):
                event_id = unquote(event_suffix.removeprefix("/"))
                state["deleted_events"].append(
                    {"calendar_id": calendar_id, "event_id": event_id}
                )
                return httpx.Response(204, request=request)

        raise AssertionError(
            f"Unexpected Google Calendar mock request: {request.method} {request.url}"
        )

    monkeypatch.setattr(
        "app.connectors.service._google_calendar_http_client",
        lambda timeout=20.0: httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout),
    )
    return state


def connect_google_calendar_oauth(client: TestClient) -> str:
    start = client.post(
        "/connectors/google-calendar/oauth/start",
        json={
            "client_id": "gcal-client-id",
            "client_secret": "gcal-client-secret",
            "login_hint": "owner@example.com",
        },
    )
    assert start.status_code == 200
    session_id = start.json()["auth_session_id"]
    finish = client.post(
        f"/connectors/google-calendar/oauth/sessions/{session_id}/finish",
        json={"code": "auth-code-1"},
    )
    assert finish.status_code == 200
    assert finish.json()["auth_state"] == "oauth_connected"
    assert finish.json()["account_email"] == "owner@example.com"
    return session_id


def test_health_and_version() -> None:
    reset_db()
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/version").json()["version"] == "0.1.0"


def test_localhost_dev_cors_accepts_nondefault_port() -> None:
    reset_db()
    client = TestClient(app)
    response = client.options(
        "/settings",
        headers={
            "Origin": "http://127.0.0.1:4174",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:4174"


def test_manual_capture_pipeline_round_trip() -> None:
    reset_db()
    client = TestClient(app)

    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "请周五前把 A 客户报价方案发我，预计需要两小时。",
            "source_label": "Audit Seed",
            "language": "zh-CN",
        },
    )
    assert input_response.status_code == 200
    input_id = input_response.json()["input_id"]

    analyze_response = client.post(f"/inputs/{input_id}/analyze")
    assert analyze_response.status_code == 200
    draft = analyze_response.json()
    assert draft["candidate_kind"] == "task"
    assert draft["evidence"][0]["quote"]
    assert draft["traceability"]["source_label"] == "Audit Seed"

    confirm_response = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "跟进 A 客户报价方案", "estimated_duration_min": 120},
    )
    assert confirm_response.status_code == 200
    work_item = confirm_response.json()
    assert work_item["kind"] == "task"

    schedule_options_response = client.post(f"/work-items/{work_item['id']}/schedule-options")
    assert schedule_options_response.status_code == 200
    options = schedule_options_response.json()
    assert options

    schedule_response = client.post(f"/work-items/{work_item['id']}/schedule", json=options[0])
    assert schedule_response.status_code == 200
    block = schedule_response.json()
    assert block["work_item_id"] == work_item["id"]

    logs_response = client.get("/logs")
    assert logs_response.status_code == 200
    assert any(event["stage"] == "schedule_created" for event in logs_response.json())


def test_publish_schedule_block_requires_google_calendar_connection() -> None:
    reset_db()
    client = TestClient(app)

    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "Please prepare the customer recap by Friday afternoon.",
            "source_label": "Publish Guard",
            "language": "en-US",
        },
    )
    input_id = input_response.json()["input_id"]
    draft = client.post(f"/inputs/{input_id}/analyze").json()
    work_item = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "Customer recap", "estimated_duration_min": 60},
    ).json()
    option = client.post(f"/work-items/{work_item['id']}/schedule-options").json()[0]
    block = client.post(f"/work-items/{work_item['id']}/schedule", json=option).json()

    publish_response = client.post(f"/schedule-blocks/{block['id']}/publish")
    assert publish_response.status_code == 400
    assert publish_response.json()["error"]["code"] == "google_calendar_not_connected"


def test_schedule_options_returns_clear_error_when_duration_exceeds_working_hours() -> None:
    reset_db()
    client = TestClient(app)

    client.patch(
        "/settings/calendar.working_hours",
        json={
            "value_json": {
                "timezone": "local",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "start": "09:00",
                "end": "10:00",
            }
        },
    )
    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "Please prepare the board memo by Friday. It needs two uninterrupted hours.",
            "source_label": "Schedule Failure",
            "language": "en-US",
        },
    )
    input_id = input_response.json()["input_id"]
    draft = client.post(f"/inputs/{input_id}/analyze").json()
    work_item = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "Prepare the board memo", "estimated_duration_min": 120},
    ).json()

    response = client.post(f"/work-items/{work_item['id']}/schedule-options")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "schedule_duration_exceeds_working_hours"
    assert "configured working-hours window" in response.json()["error"]["message"]

    refreshed = client.get(f"/work-items/{work_item['id']}").json()
    assert refreshed["status"] == "backlog"
    logs = client.get("/logs").json()
    unavailable_log = next(event for event in logs if event["stage"] == "schedule_options_unavailable")
    assert unavailable_log["details_json"]["reason_codes"] == ["duration_exceeds_working_hours_window"]


def test_publish_and_unpublish_schedule_block_persist_stub_state() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/google-calendar/connect")
    assert connect_response.status_code == 200

    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "Please block 2 hours tomorrow morning for roadmap cleanup.",
            "source_label": "Publish Flow",
            "language": "en-US",
        },
    )
    input_id = input_response.json()["input_id"]
    draft = client.post(f"/inputs/{input_id}/analyze").json()
    work_item = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "Roadmap cleanup", "estimated_duration_min": 120},
    ).json()
    option = client.post(f"/work-items/{work_item['id']}/schedule-options").json()[0]
    block = client.post(f"/work-items/{work_item['id']}/schedule", json=option).json()

    publish_response = client.post(f"/schedule-blocks/{block['id']}/publish")
    assert publish_response.status_code == 200
    published = publish_response.json()
    assert published["payload"]["external_calendar"]["provider"] == "google_calendar"
    assert published["payload"]["external_calendar"]["status"] == "published"
    assert published["payload"]["external_calendar"]["mode"] == "local_stub"
    assert (
        published["payload"]["external_calendar"]["external_event_id"] == f"gcal-stub-{block['id']}"
    )

    publish_again = client.post(f"/schedule-blocks/{block['id']}/publish")
    assert publish_again.status_code == 200
    assert (
        publish_again.json()["payload"]["external_calendar"]["external_event_id"]
        == f"gcal-stub-{block['id']}"
    )

    unpublish_response = client.post(f"/schedule-blocks/{block['id']}/unpublish")
    assert unpublish_response.status_code == 200
    assert unpublish_response.json()["payload"] == {"parent_kind": "task"}

    logs = client.get("/logs").json()
    assert any(event["stage"] == "calendar_publish_succeeded" for event in logs)
    assert any(event["stage"] == "calendar_publish_removed" for event in logs)


def test_data_export_import_round_trip_restores_scheduled_state() -> None:
    reset_db()
    client = TestClient(app)

    client.patch("/settings/language.ui_language", json={"value_json": "en-US"})
    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "Prepare the migration checklist by Friday. It should take 1 hour.",
            "source_label": "Export Round Trip",
            "language": "en-US",
        },
    )
    input_id = input_response.json()["input_id"]
    draft = client.post(f"/inputs/{input_id}/analyze").json()
    work_item = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "Migration checklist", "estimated_duration_min": 60},
    ).json()
    option = client.post(f"/work-items/{work_item['id']}/schedule-options").json()[0]
    block = client.post(f"/work-items/{work_item['id']}/schedule", json=option).json()

    export_response = client.get("/data/export")
    assert export_response.status_code == 200
    bundle = export_response.json()
    assert bundle["counts"]["schedule_blocks"] == 1
    assert bundle["counts"]["confirmed_work_items"] == 1

    client.patch("/settings/language.ui_language", json={"value_json": "zh-CN"})
    unschedule_response = client.post(f"/schedule-blocks/{block['id']}/unschedule")
    assert unschedule_response.status_code == 200
    assert client.get("/schedule-blocks").json() == []

    import_response = client.post("/data/import", json=bundle)
    assert import_response.status_code == 200
    assert import_response.json()["counts"]["schedule_blocks"] == 1

    restored_locale = next(
        item for item in client.get("/settings").json() if item["key"] == "language.ui_language"
    )
    assert restored_locale["value_json"] == "en-US"

    restored_blocks = client.get("/schedule-blocks").json()
    assert len(restored_blocks) == 1
    restored_work_items = client.get("/work-items").json()
    assert len(restored_work_items) == 1
    assert restored_work_items[0]["status"] == "scheduled"


def test_local_backup_can_be_created_listed_and_restored() -> None:
    reset_db()
    client = TestClient(app)

    backup_response = client.post("/data/backups")
    assert backup_response.status_code == 200
    backup = backup_response.json()
    backup_path = Path(backup["file_path"])
    assert backup["file_name"].startswith("taskos-backup-")
    assert backup_path.exists()

    listed_backups = client.get("/data/backups").json()
    assert any(item["backup_id"] == backup["backup_id"] for item in listed_backups)

    client.patch("/settings/language.ui_language", json={"value_json": "en-US"})
    restore_response = client.post(f"/data/backups/{backup['backup_id']}/restore")
    assert restore_response.status_code == 200
    assert restore_response.json()["backup"]["backup_id"] == backup["backup_id"]

    restored_locale = next(
        item for item in client.get("/settings").json() if item["key"] == "language.ui_language"
    )
    assert restored_locale["value_json"] == "zh-CN"

    backup_path.unlink(missing_ok=True)


def test_gmail_sync_connected_source_creates_pending_review_draft() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/gmail/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.gmail.personal.include_labels",
        json={"value_json": ["vip_clients"]},
    )
    client.patch(
        "/settings/sources.gmail.personal.fetch_thread_context",
        json={"value_json": True},
    )
    client.patch(
        "/settings/sources.gmail.personal.auto_generate_drafts",
        json={"value_json": True},
    )

    sync_response = client.post("/connectors/instances/gmail:personal/sync-now")
    assert sync_response.status_code == 200
    assert sync_response.json()["outcome"] == "success"

    inputs = [
        item for item in client.get("/inputs").json() if item["source"]["connector_id"] == "gmail"
    ]
    assert len(inputs) == 1
    input_row = inputs[0]
    assert input_row["source"]["provider_event_id"] == "gmail-stub-0"
    assert input_row["thread"]["thread_title"] == "Vip Clients vendor renewal"
    assert len(input_row["thread"]["previous_messages"]) == 2
    assert input_row["traceability"]["deep_link"]

    drafts = client.get("/drafts?status=pending_review").json()
    assert len(drafts) == 1
    draft = drafts[0]
    assert draft["title"]["value"] == "Reply to Vip Clients vendor renewal"
    assert draft["requester"]["value"] == "Client Vip Clients"
    assert draft["traceability"]["provider_message_id"] == "gmail-stub-0"
    assert draft["evidence"][0]["quote"].startswith("Client Vip Clients asked you to send")

    assert client.get("/work-items").json() == []


def test_gmail_sync_source_auto_generate_off_persists_only_canonical_input() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/gmail/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.gmail.personal.include_labels",
        json={"value_json": ["budget_follow_up"]},
    )
    client.patch(
        "/settings/sources.gmail.personal.auto_generate_drafts",
        json={"value_json": False},
    )
    client.patch("/settings/automation.auto_generate_drafts", json={"value_json": True})

    sync_response = client.post("/connectors/instances/gmail:personal/sync-now")
    assert sync_response.status_code == 200
    assert sync_response.json()["outcome"] == "success"

    inputs = [
        item for item in client.get("/inputs").json() if item["source"]["connector_id"] == "gmail"
    ]
    assert len(inputs) == 1
    assert inputs[0]["traceability"]["provider_message_id"] == "gmail-stub-0"

    assert client.get("/drafts?status=pending_review").json() == []
    assert client.get("/work-items").json() == []

    status = client.get("/connectors/status").json()
    gmail_status = next(item for item in status if item["connector_id"] == "gmail")
    assert gmail_status["status"] == "enabled"
    assert gmail_status["last_error"] is None


def test_gmail_sync_fetch_thread_context_toggle_updates_canonical_input() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/gmail/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.gmail.personal.include_labels",
        json={"value_json": ["roadmap_recap"]},
    )
    client.patch(
        "/settings/sources.gmail.personal.fetch_thread_context",
        json={"value_json": False},
    )

    first_sync = client.post("/connectors/instances/gmail:personal/sync-now")
    assert first_sync.status_code == 200
    first_input = next(
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "gmail"
        and item["source"]["provider_event_id"] == "gmail-stub-0"
    )
    assert first_input["visibility"]["thread_fidelity"] == "single_message"
    assert first_input["thread"]["previous_messages"] == []

    client.patch(
        "/settings/sources.gmail.personal.fetch_thread_context",
        json={"value_json": True},
    )
    second_sync = client.post("/connectors/instances/gmail:personal/sync-now")
    assert second_sync.status_code == 200
    second_input = next(
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "gmail"
        and item["source"]["provider_event_id"] == "gmail-stub-0"
    )
    assert second_input["input_id"] == first_input["input_id"]
    assert second_input["visibility"]["thread_fidelity"] == "full_thread"
    assert len(second_input["thread"]["previous_messages"]) == 2


def test_gmail_sync_dedupes_and_updates_existing_input_and_draft_on_repoll() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/gmail/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.gmail.personal.include_labels",
        json={"value_json": ["alpha"]},
    )

    first_sync = client.post("/connectors/instances/gmail:personal/sync-now")
    assert first_sync.status_code == 200
    first_input = next(
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "gmail"
        and item["source"]["provider_event_id"] == "gmail-stub-0"
    )
    first_draft = next(
        item
        for item in client.get("/drafts?status=pending_review").json()
        if item["traceability"]["provider_message_id"] == "gmail-stub-0"
    )

    client.patch(
        "/settings/sources.gmail.personal.include_labels",
        json={"value_json": ["focus"]},
    )
    second_sync = client.post("/connectors/instances/gmail:personal/sync-now")
    assert second_sync.status_code == 200

    updated_inputs = [
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "gmail"
        and item["source"]["provider_event_id"] == "gmail-stub-0"
    ]
    assert len(updated_inputs) == 1
    updated_input = updated_inputs[0]
    assert updated_input["input_id"] == first_input["input_id"]
    assert updated_input["thread"]["thread_title"] == "Focus vendor renewal"
    assert (
        updated_input["source"]["provider_revision"] != first_input["source"]["provider_revision"]
    )

    updated_drafts = [
        item
        for item in client.get("/drafts?status=pending_review").json()
        if item["traceability"]["provider_message_id"] == "gmail-stub-0"
    ]
    assert len(updated_drafts) == 1
    updated_draft = updated_drafts[0]
    assert updated_draft["draft_id"] == first_draft["draft_id"]
    assert updated_draft["title"]["value"] == "Reply to Focus vendor renewal"


def test_google_calendar_sync_imports_locked_events_when_auto_import_is_on() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/google-calendar/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.google_calendar.primary.read_calendars",
        json={"value_json": ["alpha"]},
    )
    client.patch("/settings/calendar.auto_import_calendar_items", json={"value_json": True})

    sync_response = client.post("/connectors/instances/google_calendar:primary/sync-now")
    assert sync_response.status_code == 200
    assert sync_response.json()["outcome"] == "success"

    work_items = client.get("/work-items").json()
    imported = [
        item for item in work_items if item["provenance"].get("source") == "google_calendar_sync"
    ]
    assert len(imported) == 1
    event = imported[0]
    assert event["kind"] == "event"
    assert event["locked"] is True
    assert event["title"] == "Alpha sync review"
    assert event["payload"]["external_calendar"]["external_event_id"] == "gcal-stub-0"
    assert event["traceability"]["source_label"] == "Google Calendar / alpha"

    inputs = client.get("/inputs").json()
    calendar_inputs = [
        item for item in inputs if item["source"]["connector_id"] == "google_calendar"
    ]
    assert len(calendar_inputs) == 1
    assert calendar_inputs[0]["source"]["provider_event_id"] == "gcal-stub-0"


def test_google_calendar_sync_auto_import_off_creates_review_drafts() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/google-calendar/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.google_calendar.primary.read_calendars",
        json={"value_json": ["beta"]},
    )
    client.patch("/settings/calendar.auto_import_calendar_items", json={"value_json": False})

    sync_response = client.post("/connectors/instances/google_calendar:primary/sync-now")
    assert sync_response.status_code == 200
    assert sync_response.json()["outcome"] == "success"

    work_items = client.get("/work-items").json()
    imported = [
        item for item in work_items if item["provenance"].get("source") == "google_calendar_sync"
    ]
    assert imported == []

    drafts = client.get("/drafts?status=pending_review").json()
    google_calendar_drafts = [
        draft for draft in drafts if draft["traceability"].get("provider_event_id") == "gcal-stub-0"
    ]
    assert len(google_calendar_drafts) == 1
    draft = google_calendar_drafts[0]
    assert draft["candidate_kind"] == "event"
    assert draft["title"]["value"] == "Beta sync review"
    assert draft["traceability"]["source_label"] == "Google Calendar / beta"
    assert draft["evidence"][0]["deep_link"]


def test_google_calendar_sync_dedupes_and_updates_existing_imported_event() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/google-calendar/connect")
    assert connect_response.status_code == 200
    client.patch(
        "/settings/sources.google_calendar.primary.read_calendars",
        json={"value_json": ["alpha"]},
    )

    first_sync = client.post("/connectors/instances/google_calendar:primary/sync-now")
    assert first_sync.status_code == 200
    first_event = next(
        item
        for item in client.get("/work-items").json()
        if item["payload"].get("external_calendar", {}).get("external_event_id") == "gcal-stub-0"
    )

    client.patch(
        "/settings/sources.google_calendar.primary.read_calendars",
        json={"value_json": ["focus"]},
    )
    second_sync = client.post("/connectors/instances/google_calendar:primary/sync-now")
    assert second_sync.status_code == 200

    work_items = [
        item
        for item in client.get("/work-items").json()
        if item["payload"].get("external_calendar", {}).get("external_event_id") == "gcal-stub-0"
    ]
    assert len(work_items) == 1
    updated_event = work_items[0]
    assert updated_event["id"] == first_event["id"]
    assert updated_event["title"] == "Focus sync review"
    assert updated_event["traceability"]["source_label"] == "Google Calendar / focus"

    inputs = [
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "google_calendar"
        and item["source"]["provider_event_id"] == "gcal-stub-0"
    ]
    assert len(inputs) == 1
    assert inputs[0]["thread"]["thread_title"] == "Focus sync review"


def test_settings_manual_and_preference_chat() -> None:
    reset_db()
    client = TestClient(app)

    settings_response = client.get("/settings")
    assert settings_response.status_code == 200

    meta_response = client.get("/settings/meta")
    assert meta_response.status_code == 200
    meta = meta_response.json()
    assert meta["vault_path"]
    assert meta["db_path"].endswith("taskos.dev.sqlite") or meta["db_path"].endswith(
        "taskos.sqlite"
    )
    setting_keys = {item["key"] for item in settings_response.json()}
    assert "automation.auto_generate_drafts" in setting_keys
    assert "models.provider_backend" in setting_keys
    assert "models.manual_work_item_extraction_model" in setting_keys
    assert "sources.gmail.personal.include_labels" in setting_keys
    assert "sources.google_calendar.primary.read_calendars" in setting_keys

    patch_response = client.patch(
        "/settings/models.active_preset",
        json={"value_json": "balanced"},
    )
    assert patch_response.status_code == 200
    assert patch_response.json()["value_json"] == "balanced"

    manual_index = client.get("/manual/index")
    assert manual_index.status_code == 200
    manual_entries = manual_index.json()
    manual_ids = {entry["id"] for entry in manual_entries}
    for required_id in (
        "manual.calendar.publish_to_google_calendar",
        "manual.calendar.events_vs_tasks",
        "manual.settings.auto_import_calendar_items",
        "manual.settings.auto_publish_after_confirm_schedule",
        "manual.sources.gmail_setup",
        "manual.sources.google_calendar_setup",
        "manual.language.agent_output_language",
    ):
        assert required_id in manual_ids
    for entry in manual_entries:
        for related_entry in entry["related_entries"]:
            assert related_entry in manual_ids

    manual_search = client.get(
        "/manual/search",
        params={"q": "Confirm & Schedule 后直接发布到 Google Calendar"},
    )
    assert manual_search.status_code == 200
    manual_search_results = manual_search.json()
    assert manual_search_results
    assert manual_search_results[0]["id"] == "manual.calendar.publish_to_google_calendar"
    assert "automation.ask_before_calendar_publish" in manual_search_results[0]["settings_paths"]

    settings_path_search = client.get(
        "/manual/search",
        params={"q": "automation.ask_before_calendar_publish"},
    )
    assert settings_path_search.status_code == 200
    settings_path_ids = {entry["id"] for entry in settings_path_search.json()}
    assert "manual.calendar.publish_to_google_calendar" in settings_path_ids
    assert "manual.settings.auto_publish_after_confirm_schedule" in settings_path_ids

    help_response = client.get("/help/tooltips")
    assert help_response.status_code == 200
    help_keys = {entry["key"] for entry in help_response.json()}
    assert "automation.auto_generate_drafts" in help_keys
    assert "privacy.raw_snapshot_retention_days" in help_keys
    assert "models.provider_backend" in help_keys
    assert "models.ollama_base_url" in help_keys
    assert "sources.gmail.personal.include_labels" in help_keys
    assert "sources.google_calendar.primary.read_calendars" in help_keys

    preset_help = client.get("/help/tooltips/models.active_preset")
    assert preset_help.status_code == 200
    assert preset_help.json()["related_manual_entry"] == "manual.models.choose_model_preset"

    rule_response = client.post(
        "/preference-chat/messages",
        json={"text": "上午 9 到 11 点留给 deep work。"},
    )
    assert rule_response.status_code == 200
    rule_id = rule_response.json()["id"]
    confirm_rule = client.post(f"/rules/{rule_id}/confirm")
    assert confirm_rule.status_code == 200
    assert confirm_rule.json()["status"] == "active"


def test_models_status_exposes_routing_and_ollama_health(monkeypatch) -> None:
    reset_db()
    client = TestClient(app)

    client.patch("/settings/models.active_preset", json={"value_json": "manual"})
    client.patch("/settings/models.provider_backend", json={"value_json": "ollama"})
    client.patch(
        "/settings/models.manual_work_item_extraction_model", json={"value_json": "llama3.1:8b"}
    )

    monkeypatch.setattr(
        "app.ai.model_router.check_ollama_health",
        lambda *, base_url: OllamaHealthStatus(
            base_url=base_url,
            healthy=True,
            checked_at=datetime.utcnow(),
            available_models=["llama3.1:8b"],
            error=None,
        ),
    )

    response = client.get("/models/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["active_preset"] == "manual"
    assert payload["provider_backend"] == "ollama"
    extraction_stage = next(
        item for item in payload["stages"] if item["stage"] == "work_item_extraction"
    )
    assert extraction_stage["model_name"] == "llama3.1:8b"
    assert extraction_stage["source"] == "manual"
    assert payload["ollama"]["healthy"] is True
    assert payload["ollama"]["available_models"] == ["llama3.1:8b"]


def test_ollama_invalid_output_does_not_persist_bad_draft(monkeypatch) -> None:
    reset_db()
    client = TestClient(app)
    client.patch("/settings/models.provider_backend", json={"value_json": "ollama"})
    client.patch("/settings/models.active_preset", json={"value_json": "manual"})

    def raise_invalid(**_: object) -> dict:
        raise TaskOSError(
            "Ollama returned invalid JSON for work item extraction.", 422, "ollama_invalid_json"
        )

    monkeypatch.setattr("app.ai.model_router.extract_with_ollama", raise_invalid)

    input_response = client.post(
        "/inputs/manual",
        json={"raw_text": "Please draft the travel plan by Friday.", "language": "en-US"},
    )
    input_id = input_response.json()["input_id"]

    analyze_response = client.post(f"/inputs/{input_id}/analyze")
    assert analyze_response.status_code == 422
    assert analyze_response.json()["error"]["code"] == "ollama_invalid_json"
    assert client.get("/drafts?status=pending_review").json() == []

    logs = client.get("/logs").json()
    assert any(event["stage"] == "analyze_failed" for event in logs)


def test_ignore_draft_persists_ignored_state() -> None:
    reset_db()
    client = TestClient(app)

    input_response = client.post(
        "/inputs/manual",
        json={"raw_text": "Please send the final budget draft by Friday.", "language": "en-US"},
    )
    input_id = input_response.json()["input_id"]
    draft = client.post(f"/inputs/{input_id}/analyze").json()

    ignore_response = client.post(f"/drafts/{draft['draft_id']}/ignore")
    assert ignore_response.status_code == 200

    ignored = client.get(f"/drafts/{draft['draft_id']}").json()
    assert ignored["status"] == "ignored"
    assert client.get("/drafts?status=pending_review").json() == []


def test_connector_stub_connect_and_disconnect_updates_source_state() -> None:
    reset_db()
    client = TestClient(app)

    connect_response = client.post("/connectors/gmail/connect")
    assert connect_response.status_code == 200
    assert connect_response.json()["auth_state"] == "stub_connected"
    assert connect_response.json()["account_email"] == "local-placeholder@gmail.local"

    instance = client.get("/connectors/instances").json()
    gmail = next(item for item in instance if item["id"] == "gmail:personal")
    assert gmail["enabled"] is True

    auth_state = client.get("/settings/sources.gmail.personal.auth_state")
    assert auth_state.status_code == 200
    assert auth_state.json()["value_json"] == "stub_connected"

    disconnect_response = client.post("/connectors/gmail/disconnect")
    assert disconnect_response.status_code == 200
    assert disconnect_response.json()["auth_state"] == "disconnected"

    instance = client.get("/connectors/instances").json()
    gmail = next(item for item in instance if item["id"] == "gmail:personal")
    assert gmail["enabled"] is False

    auth_state = client.get("/settings/sources.gmail.personal.auth_state")
    assert auth_state.status_code == 200
    assert auth_state.json()["value_json"] == "disconnected"


def test_gmail_oauth_start_exposes_session_status_and_callback() -> None:
    reset_db()
    client = TestClient(app)

    response = client.post(
        "/connectors/gmail/oauth/start",
        json={
            "client_id": "gmail-client-id",
            "login_hint": "owner@example.com",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["redirect_uri"] == "http://testserver/connectors/gmail/oauth/callback"
    assert "accounts.google.com" in payload["authorize_url"]

    status = client.get(f"/connectors/gmail/oauth/sessions/{payload['auth_session_id']}")
    assert status.status_code == 200
    assert status.json()["status"] == "pending_user"
    assert status.json()["authorize_url"] == payload["authorize_url"]

    oauth_client_id = client.get("/settings/sources.gmail.personal.oauth_client_id")
    assert oauth_client_id.status_code == 200
    assert oauth_client_id.json()["value_json"] == "gmail-client-id"


def test_gmail_oauth_finish_stores_secret_and_live_sync_imports_review_draft(monkeypatch) -> None:
    reset_db()
    install_gmail_mock_transport(monkeypatch)
    client = TestClient(app)

    start = client.post(
        "/connectors/gmail/oauth/start",
        json={
            "client_id": "gmail-client-id",
            "client_secret": "gmail-client-secret",
            "login_hint": "owner@example.com",
        },
    )
    assert start.status_code == 200
    session_id = start.json()["auth_session_id"]

    finish = client.post(
        f"/connectors/gmail/oauth/sessions/{session_id}/finish",
        json={"code": "auth-code-1"},
    )
    assert finish.status_code == 200
    assert finish.json()["auth_state"] == "oauth_connected"
    assert finish.json()["account_email"] == "owner@example.com"

    session_status = client.get(f"/connectors/gmail/oauth/sessions/{session_id}")
    assert session_status.status_code == 200
    assert session_status.json()["status"] == "connected"
    assert session_status.json()["account_email"] == "owner@example.com"

    secret_ref_response = client.get("/settings/sources.gmail.personal.secret_ref")
    assert secret_ref_response.status_code == 200
    secret_ref = secret_ref_response.json()["value_json"]
    assert secret_ref["backend"] == "memory"
    assert "access_token" not in json.dumps(secret_ref)

    logs_snapshot = json.dumps(client.get("/logs").json())
    assert "ya29.access-token" not in logs_snapshot
    assert "1//refresh-token" not in logs_snapshot

    sync = client.post("/connectors/instances/gmail:personal/sync-now")
    assert sync.status_code == 200
    assert sync.json()["outcome"] == "success"
    assert "Imported 1 new Gmail messages" in sync.json()["message"]

    inputs = [
        item for item in client.get("/inputs").json() if item["source"]["connector_id"] == "gmail"
    ]
    assert len(inputs) == 1
    assert inputs[0]["source"]["provider_event_id"] == "msg-1"
    assert inputs[0]["thread"]["thread_title"] == "Q3 recap"
    assert len(inputs[0]["thread"]["previous_messages"]) == 1

    drafts = client.get("/drafts?status=pending_review").json()
    assert len(drafts) == 1
    assert drafts[0]["title"]["value"] == "Review Gmail: Q3 recap"


def test_gmail_oauth_disconnect_removes_stored_secret(monkeypatch) -> None:
    reset_db()
    install_gmail_mock_transport(monkeypatch)
    client = TestClient(app)

    start = client.post(
        "/connectors/gmail/oauth/start",
        json={"client_id": "gmail-client-id"},
    )
    session_id = start.json()["auth_session_id"]
    finish = client.post(
        f"/connectors/gmail/oauth/sessions/{session_id}/finish",
        json={"code": "auth-code-1"},
    )
    assert finish.status_code == 200

    secret_ref_payload = client.get(
        "/settings/sources.gmail.personal.secret_ref"
    ).json()["value_json"]
    store = get_secret_store()
    raw_secret = store.get(SecretReference(**secret_ref_payload))
    assert raw_secret is not None

    disconnect = client.post("/connectors/gmail/disconnect")
    assert disconnect.status_code == 200
    assert disconnect.json()["auth_state"] == "disconnected"

    secret_ref_after = client.get(
        "/settings/sources.gmail.personal.secret_ref"
    ).json()["value_json"]
    assert secret_ref_after is None
    assert store.get(SecretReference(**secret_ref_payload)) is None


def test_google_calendar_oauth_start_exposes_session_status_and_callback() -> None:
    reset_db()
    client = TestClient(app)

    response = client.post(
        "/connectors/google-calendar/oauth/start",
        json={
            "client_id": "gcal-client-id",
            "login_hint": "owner@example.com",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["redirect_uri"] == "http://testserver/connectors/google-calendar/oauth/callback"
    assert "accounts.google.com" in payload["authorize_url"]

    status = client.get(f"/connectors/google-calendar/oauth/sessions/{payload['auth_session_id']}")
    assert status.status_code == 200
    assert status.json()["status"] == "pending_user"
    assert status.json()["authorize_url"] == payload["authorize_url"]

    oauth_client_id = client.get("/settings/sources.google_calendar.primary.oauth_client_id")
    assert oauth_client_id.status_code == 200
    assert oauth_client_id.json()["value_json"] == "gcal-client-id"


def test_google_calendar_oauth_finish_populates_settings_and_live_sync_imports_locked_event(
    monkeypatch,
) -> None:
    reset_db()
    install_google_calendar_mock_transport(monkeypatch)
    client = TestClient(app)

    session_id = connect_google_calendar_oauth(client)

    session_status = client.get(f"/connectors/google-calendar/oauth/sessions/{session_id}")
    assert session_status.status_code == 200
    assert session_status.json()["status"] == "connected"
    assert session_status.json()["account_email"] == "owner@example.com"

    secret_ref_response = client.get("/settings/sources.google_calendar.primary.secret_ref")
    assert secret_ref_response.status_code == 200
    secret_ref = secret_ref_response.json()["value_json"]
    assert secret_ref["backend"] == "memory"
    assert "access_token" not in json.dumps(secret_ref)

    logs_snapshot = json.dumps(client.get("/logs").json())
    assert "ya29.gcal-access" not in logs_snapshot
    assert "1//gcal-refresh" not in logs_snapshot

    available_calendars = client.get(
        "/settings/sources.google_calendar.primary.available_calendars"
    ).json()["value_json"]
    assert [item["id"] for item in available_calendars] == [
        "owner@example.com",
        "alpha",
        "team@group.calendar.google.com",
    ]
    assert (
        client.get("/settings/sources.google_calendar.primary.read_calendars").json()["value_json"]
        == ["owner@example.com"]
    )
    assert (
        client.get("/settings/sources.google_calendar.primary.default_write_calendar").json()[
            "value_json"
        ]
        == "owner@example.com"
    )

    client.patch(
        "/settings/sources.google_calendar.primary.read_calendars",
        json={"value_json": ["alpha"]},
    )
    client.patch("/settings/calendar.auto_import_calendar_items", json={"value_json": True})

    sync = client.post("/connectors/instances/google_calendar:primary/sync-now")
    assert sync.status_code == 200
    assert sync.json()["outcome"] == "success"
    assert "Imported 1 new Google Calendar events" in sync.json()["message"]

    inputs = [
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "google_calendar"
    ]
    assert len(inputs) == 1
    assert inputs[0]["source"]["provider_event_id"] == "evt-1"
    assert inputs[0]["source"]["calendar_id"] == "alpha"

    work_items = [
        item for item in client.get("/work-items").json() if item["provenance"].get("source") == "google_calendar_sync"
    ]
    assert len(work_items) == 1
    event = work_items[0]
    assert event["kind"] == "event"
    assert event["locked"] is True
    assert event["title"] == "Alpha sync review"
    assert event["payload"]["external_calendar"]["external_event_id"] == "evt-1"
    assert event["traceability"]["source_label"] == "Google Calendar / alpha"

    drafts = client.get("/drafts?status=pending_review").json()
    assert all(draft["traceability"].get("provider_event_id") != "evt-1" for draft in drafts)


def test_google_calendar_oauth_live_sync_auto_import_off_creates_review_draft(
    monkeypatch,
) -> None:
    reset_db()
    install_google_calendar_mock_transport(monkeypatch)
    client = TestClient(app)

    connect_google_calendar_oauth(client)
    client.patch(
        "/settings/sources.google_calendar.primary.read_calendars",
        json={"value_json": ["alpha"]},
    )
    client.patch("/settings/calendar.auto_import_calendar_items", json={"value_json": False})

    sync = client.post("/connectors/instances/google_calendar:primary/sync-now")
    assert sync.status_code == 200
    assert sync.json()["outcome"] == "success"
    assert "Created 1 Google Calendar Inbox drafts" in sync.json()["message"]

    work_items = [
        item for item in client.get("/work-items").json() if item["provenance"].get("source") == "google_calendar_sync"
    ]
    assert work_items == []

    drafts = client.get("/drafts?status=pending_review").json()
    google_calendar_drafts = [
        draft for draft in drafts if draft["traceability"].get("provider_event_id") == "evt-1"
    ]
    assert len(google_calendar_drafts) == 1
    draft = google_calendar_drafts[0]
    assert draft["candidate_kind"] == "event"
    assert draft["title"]["value"] == "Alpha sync review"
    assert draft["traceability"]["calendar_id"] == "alpha"
    assert draft["traceability"]["source_label"] == "Google Calendar / alpha"
    assert draft["evidence"][0]["deep_link"]


def test_google_calendar_live_publish_and_unpublish_calls_provider(monkeypatch) -> None:
    reset_db()
    calendar_state = install_google_calendar_mock_transport(monkeypatch)
    client = TestClient(app)

    connect_google_calendar_oauth(client)
    client.patch(
        "/settings/sources.google_calendar.primary.default_write_calendar",
        json={"value_json": "team@group.calendar.google.com"},
    )

    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "Please block 2 hours tomorrow morning for roadmap cleanup.",
            "source_label": "Publish Flow Live",
            "language": "en-US",
        },
    )
    input_id = input_response.json()["input_id"]
    draft = client.post(f"/inputs/{input_id}/analyze").json()
    work_item = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "Roadmap cleanup", "estimated_duration_min": 120},
    ).json()
    option = client.post(f"/work-items/{work_item['id']}/schedule-options").json()[0]
    block = client.post(f"/work-items/{work_item['id']}/schedule", json=option).json()

    publish_response = client.post(f"/schedule-blocks/{block['id']}/publish")
    assert publish_response.status_code == 200
    published = publish_response.json()
    assert published["payload"]["external_calendar"]["provider"] == "google_calendar"
    assert published["payload"]["external_calendar"]["mode"] == "oauth_live"
    assert published["payload"]["external_calendar"]["external_event_id"] == "live-evt-123"
    assert (
        published["payload"]["external_calendar"]["calendar_id"]
        == "team@group.calendar.google.com"
    )
    assert published["payload"]["external_calendar"]["account_email"] == "owner@example.com"

    assert len(calendar_state["insert_payloads"]) == 1
    insert = calendar_state["insert_payloads"][0]
    assert insert["calendar_id"] == "team@group.calendar.google.com"
    assert insert["payload"]["summary"] == "Roadmap cleanup"
    assert insert["payload"]["start"]["dateTime"]
    assert insert["payload"]["end"]["dateTime"]

    unpublish_response = client.post(f"/schedule-blocks/{block['id']}/unpublish")
    assert unpublish_response.status_code == 200
    assert unpublish_response.json()["payload"] == {"parent_kind": "task"}
    assert calendar_state["deleted_events"] == [
        {
            "calendar_id": "team@group.calendar.google.com",
            "event_id": "live-evt-123",
        }
    ]


def test_google_calendar_oauth_disconnect_removes_stored_secret(monkeypatch) -> None:
    reset_db()
    install_google_calendar_mock_transport(monkeypatch)
    client = TestClient(app)

    connect_google_calendar_oauth(client)

    secret_ref_payload = client.get(
        "/settings/sources.google_calendar.primary.secret_ref"
    ).json()["value_json"]
    store = get_secret_store()
    raw_secret = store.get(SecretReference(**secret_ref_payload))
    assert raw_secret is not None
    assert client.get("/settings/sources.google_calendar.primary.available_calendars").json()[
        "value_json"
    ]

    disconnect = client.post("/connectors/google-calendar/disconnect")
    assert disconnect.status_code == 200
    assert disconnect.json()["auth_state"] == "disconnected"

    secret_ref_after = client.get(
        "/settings/sources.google_calendar.primary.secret_ref"
    ).json()["value_json"]
    available_after = client.get(
        "/settings/sources.google_calendar.primary.available_calendars"
    ).json()["value_json"]
    assert secret_ref_after is None
    assert available_after == []
    assert store.get(SecretReference(**secret_ref_payload)) is None

    publish_after_disconnect = client.post("/schedule-blocks/missing/publish")
    assert publish_after_disconnect.status_code == 404


def test_connector_bootstrap_is_stable_under_parallel_sessions() -> None:
    reset_db()
    barrier = Barrier(6)

    def bootstrap_once() -> None:
        with SessionLocal() as db:
            barrier.wait(timeout=5)
            ensure_connector_instances(db)

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(bootstrap_once) for _ in range(6)]
        for future in futures:
            future.result()

    with SessionLocal() as db:
        rows = db.query(ConnectorInstanceModel).order_by(ConnectorInstanceModel.id.asc()).all()
        assert [row.id for row in rows] == [
            "gmail:personal",
            "google_calendar:primary",
            "manual:local",
        ]


def test_connector_instances_support_toggle_and_sync_state() -> None:
    reset_db()
    client = TestClient(app)

    manifests = client.get("/connectors/manifests")
    assert manifests.status_code == 200
    assert any(item["connector_id"] == "gmail" for item in manifests.json())

    instances = client.get("/connectors/instances")
    assert instances.status_code == 200
    gmail = next(item for item in instances.json() if item["id"] == "gmail:personal")
    assert gmail["enabled"] is False

    updated = client.patch(
        "/connectors/instances/gmail:personal",
        json={"enabled": True, "polling_interval_min": 10},
    )
    assert updated.status_code == 200
    assert updated.json()["enabled"] is True
    assert updated.json()["polling_interval_min"] == 10

    sync_response = client.post("/connectors/instances/gmail:personal/sync-now")
    assert sync_response.status_code == 200
    assert sync_response.json()["outcome"] == "error"
    assert "OAuth connection not configured yet" in sync_response.json()["message"]

    status = client.get("/connectors/status")
    gmail_status = next(item for item in status.json() if item["connector_id"] == "gmail")
    assert gmail_status["status"] == "error"
    assert gmail_status["last_error"]
