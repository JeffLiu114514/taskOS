from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_api import install_gmail_mock_transport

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

REPO_ROOT = Path(__file__).resolve().parents[3]
TEST_SET_PATH = REPO_ROOT / ".local" / "generated-test-sets" / "taskos-mvp-minimal.json"
GENERATOR_PATH = REPO_ROOT / "scripts" / "generate_taskos_test_set.py"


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


def load_generated_suite() -> dict:
    if not TEST_SET_PATH.exists():
        subprocess.run([sys.executable, str(GENERATOR_PATH)], check=True, cwd=REPO_ROOT)
    return json.loads(TEST_SET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", load_generated_suite()["cases"], ids=lambda case: case["id"])
def test_generated_minimal_suite(case: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    reset_db()
    client = TestClient(app)

    if case["kind"] == "manual_work_item_flow":
        run_manual_work_item_case(client, case)
    elif case["kind"] == "system_validation":
        run_system_validation_case(client, case)
    elif case["kind"] == "preference_rule_flow":
        run_preference_rule_case(client, case)
    elif case["kind"] in {"ui_capture_setting_boundary", "ui_schedule_publish_confirmation"}:
        pytest.skip("UI-only generated case is verified through Playwright.")
    elif case["kind"] == "connector_gmail_flow":
        run_connector_gmail_case(client, case)
    elif case["kind"] == "connector_gmail_oauth_flow":
        run_connector_gmail_oauth_case(client, case, monkeypatch)
    elif case["kind"] == "connector_google_calendar_flow":
        run_connector_google_calendar_case(client, case)
    elif case["kind"] == "data_sync_flow":
        run_data_sync_case(client, case)
    else:
        raise AssertionError(f"Unsupported case kind: {case['kind']}")


def run_manual_work_item_case(client: TestClient, case: dict) -> None:
    for key, value in case.get("preconditions", {}).get("settings", {}).items():
        patch_response = client.patch(f"/settings/{key}", json={"value_json": value})
        assert patch_response.status_code == 200

    input_payload = case["input"]
    input_response = client.post("/inputs/manual", json=input_payload)
    assert input_response.status_code == 200
    input_id = input_response.json()["input_id"]
    assert_expected_canonical_input(
        client, input_id, case["expected"].get("canonical_input")
    )

    analyze_response = None
    draft = None
    work_item = None

    for action in case["actions"]:
        if action["type"] == "analyze":
            analyze_response = client.post(f"/inputs/{input_id}/analyze")
            assert analyze_response.status_code == 200
            draft = analyze_response.json()
            expected_draft = case["expected"]["draft"]
            assert draft["candidate_kind"] == expected_draft["candidate_kind"]
            if "title_contains" in expected_draft:
                assert expected_draft["title_contains"] in draft["title"]["value"]
            if "evidence_quote_contains" in expected_draft:
                assert expected_draft["evidence_quote_contains"] in draft["evidence"][0]["quote"]
        elif action["type"] == "confirm":
            assert draft is not None
            confirm_response = client.post(f"/drafts/{draft['draft_id']}/confirm", json=action)
            assert confirm_response.status_code == 200
            work_item = confirm_response.json()
            expected_item = case["expected"]["work_item"]
            assert work_item["kind"] == expected_item["kind"]
            assert work_item["status"] == expected_item.get(
                "status_after_confirm", expected_item["status"]
            )
            assert expected_item["title_contains"] in work_item["title"]
            assert_expected_work_item(work_item, expected_item, input_id=input_id)
        elif action["type"] == "schedule_first_option":
            assert work_item is not None
            options_response = client.post(f"/work-items/{work_item['id']}/schedule-options")
            assert options_response.status_code == 200
            options = options_response.json()
            assert options
            schedule_response = client.post(
                f"/work-items/{work_item['id']}/schedule", json=options[0]
            )
            assert schedule_response.status_code == 200
            scheduled_block = schedule_response.json()
            expected_block = case["expected"]["schedule_block"]
            assert expected_block["title_contains"] in scheduled_block["title"]
            if expected_block.get("references_confirmed_work_item"):
                assert scheduled_block["work_item_id"] == work_item["id"]
            if "payload_parent_kind" in expected_block:
                assert (
                    scheduled_block["payload"]["parent_kind"]
                    == expected_block["payload_parent_kind"]
                )
            for reason_code in expected_block.get("reason_codes_contains", []):
                assert reason_code in scheduled_block["reason_codes"]
            blocks = client.get("/schedule-blocks").json()
            assert len(blocks) == expected_block["count"]
            assert expected_block["title_contains"] in blocks[0]["title"]
            refreshed = client.get(f"/work-items/{work_item['id']}").json()
            assert refreshed["status"] == case["expected"]["work_item"]["status"]
            assert refreshed["kind"] == case["expected"]["work_item"]["kind"]
        elif action["type"] == "schedule_should_fail":
            assert work_item is not None
            error_response = client.post(f"/work-items/{work_item['id']}/schedule-options")
            assert error_response.status_code == case["expected"]["schedule_error"]["status_code"]
            assert (
                error_response.json()["error"]["code"]
                == case["expected"]["schedule_error"]["error_code"]
            )
            if "message_contains" in case["expected"]["schedule_error"]:
                assert (
                    case["expected"]["schedule_error"]["message_contains"]
                    in error_response.json()["error"]["message"]
                )
            if "work_item" in case["expected"]:
                refreshed = client.get(f"/work-items/{work_item['id']}").json()
                assert refreshed["status"] == case["expected"]["work_item"]["status"]
                assert refreshed["kind"] == case["expected"]["work_item"]["kind"]
        elif action["type"] == "ignore":
            assert draft is not None
            ignore_response = client.post(f"/drafts/{draft['draft_id']}/ignore")
            assert ignore_response.status_code == 200
            ignored = client.get(f"/drafts/{draft['draft_id']}").json()
            assert ignored["status"] == case["expected"]["ignored_status"]
            assert (
                len(client.get("/work-items").json())
                == case["expected"]["confirmed_work_item_count"]
            )
        else:
            raise AssertionError(f"Unsupported manual action: {action['type']}")

    assert_log_stages(client, case["expected"].get("logs", {}).get("stages", []))


def run_system_validation_case(client: TestClient, case: dict) -> None:
    settings_response = client.get("/settings")
    assert settings_response.status_code == 200
    settings = settings_response.json()
    keys = {item["key"] for item in settings}
    for expected_key in case["expected"]["settings_keys"]:
        assert expected_key in keys

    for action in case["actions"]:
        if action["type"] == "patch_setting":
            patch_response = client.patch(
                f"/settings/{action['key']}", json={"value_json": action["value"]}
            )
            assert patch_response.status_code == 200
            assert patch_response.json()["key"] == case["expected"]["patched_setting"]["key"]
            assert (
                patch_response.json()["value_json"]
                == case["expected"]["patched_setting"]["value_json"]
            )
            setting_response = client.get(f"/settings/{action['key']}")
            assert setting_response.status_code == 200
            assert (
                setting_response.json()["value_json"]
                == case["expected"]["patched_setting"]["value_json"]
            )
        elif action["type"] == "get_manual_index":
            manual_index = client.get("/manual/index")
            assert manual_index.status_code == 200
            manual_ids = {entry["id"] for entry in manual_index.json()}
            for entry_id in case["expected"]["manual_entry_ids"]:
                assert entry_id in manual_ids
        elif action["type"] == "get_connector_manifests":
            manifests = client.get("/connectors/manifests")
            assert manifests.status_code == 200
            connector_ids = {entry["connector_id"] for entry in manifests.json()}
            for connector_id in case["expected"]["connector_ids"]:
                assert connector_id in connector_ids


def run_preference_rule_case(client: TestClient, case: dict) -> None:
    send_response = client.post("/preference-chat/messages", json=case["input"])
    assert send_response.status_code == 200
    draft = send_response.json()
    assert draft["rule_kind"] == case["expected"]["rule_kind"]

    confirm_response = client.post(f"/rules/{draft['id']}/confirm")
    assert confirm_response.status_code == 200
    assert confirm_response.json()["status"] == "active"

    active_rules = client.get("/rules").json()
    assert len(active_rules) == case["expected"]["active_rule_count"]
    assert_log_stages(client, case["expected"].get("logs", {}).get("stages", []))


def run_connector_gmail_case(client: TestClient, case: dict) -> None:
    preconditions = case.get("preconditions", {})
    if preconditions.get("connect"):
        connect_response = client.post("/connectors/gmail/connect")
        assert connect_response.status_code == 200

    for key, value in preconditions.get("settings", {}).items():
        patch_response = client.patch(f"/settings/{key}", json={"value_json": value})
        assert patch_response.status_code == 200

    for action in case["actions"]:
        if action["type"] == "sync_gmail":
            sync_response = client.post("/connectors/instances/gmail:personal/sync-now")
            assert sync_response.status_code == 200
            assert sync_response.json()["outcome"] == "success"
        else:
            raise AssertionError(f"Unsupported Gmail connector action: {action['type']}")

    inputs = [
        item for item in client.get("/inputs").json() if item["source"]["connector_id"] == "gmail"
    ]
    drafts = [
        item
        for item in client.get("/drafts?status=pending_review").json()
        if item["traceability"].get("provider_message_id")
    ]
    assert len(inputs) == case["expected"]["input_count"]
    assert len(drafts) == case["expected"]["draft_count"]
    assert len(client.get("/work-items").json()) == case["expected"]["work_item_count"]

    if inputs:
        assert (
            inputs[0]["source"]["provider_event_id"] == case["expected"]["input_provider_event_id"]
        )
    if drafts:
        assert drafts[0]["title"]["value"] == case["expected"]["draft_title"]
        assert len(drafts[0]["source_input_ids"]) == 1
        input_row = next(
            item for item in inputs if item["input_id"] == drafts[0]["source_input_ids"][0]
        )
        assert (
            len(input_row["thread"]["previous_messages"])
            == case["expected"]["previous_messages_count"]
        )

    assert_log_stages(client, case["expected"].get("logs", {}).get("stages", []))


def run_connector_gmail_oauth_case(
    client: TestClient,
    case: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_gmail_mock_transport(monkeypatch)

    session_id = None
    secret_ref_payload = None
    export_bundle = None
    raw_secret = None

    for action in case["actions"]:
        if action["type"] == "start_gmail_oauth":
            start_response = client.post(
                "/connectors/gmail/oauth/start",
                json={
                    "client_id": action["client_id"],
                    "client_secret": action["client_secret"],
                    "login_hint": action["login_hint"],
                },
            )
            assert start_response.status_code == 200
            session_id = start_response.json()["auth_session_id"]
        elif action["type"] == "finish_gmail_oauth":
            assert session_id is not None
            finish_response = client.post(
                f"/connectors/gmail/oauth/sessions/{session_id}/finish",
                json={"code": action["code"]},
            )
            assert finish_response.status_code == 200
            assert (
                finish_response.json()["auth_state"] == case["expected"]["auth_state_after_finish"]
            )
            assert finish_response.json()["account_email"] == case["expected"]["account_email"]

            status_response = client.get(f"/connectors/gmail/oauth/sessions/{session_id}")
            assert status_response.status_code == 200
            assert (
                status_response.json()["status"] == case["expected"]["session_status_after_finish"]
            )
            assert status_response.json()["account_email"] == case["expected"]["account_email"]

            oauth_client_id_response = client.get(
                "/settings/sources.gmail.personal.oauth_client_id"
            )
            assert oauth_client_id_response.status_code == 200
            assert (
                oauth_client_id_response.json()["value_json"] == case["expected"]["oauth_client_id"]
            )

            secret_ref_response = client.get("/settings/sources.gmail.personal.secret_ref")
            assert secret_ref_response.status_code == 200
            secret_ref_payload = secret_ref_response.json()["value_json"]
            assert secret_ref_payload["backend"] == case["expected"]["secret_ref_backend"]
            for sensitive_value in case["expected"]["sensitive_strings"]:
                assert sensitive_value not in json.dumps(secret_ref_payload)

            raw_secret = get_secret_store().get(SecretReference(**secret_ref_payload))
            assert raw_secret is not None
        elif action["type"] == "sync_gmail":
            sync_response = client.post("/connectors/instances/gmail:personal/sync-now")
            assert sync_response.status_code == 200
            assert sync_response.json()["outcome"] == "success"
        elif action["type"] == "export_data":
            export_response = client.get("/data/export")
            assert export_response.status_code == 200
            export_bundle = export_response.json()
        elif action["type"] == "disconnect_gmail":
            assert secret_ref_payload is not None
            disconnect_response = client.post("/connectors/gmail/disconnect")
            assert disconnect_response.status_code == 200
            assert (
                disconnect_response.json()["auth_state"]
                == case["expected"]["auth_state_after_disconnect"]
            )

            secret_ref_after = client.get("/settings/sources.gmail.personal.secret_ref")
            assert secret_ref_after.status_code == 200
            assert secret_ref_after.json()["value_json"] is None
            assert get_secret_store().get(SecretReference(**secret_ref_payload)) is None
        else:
            raise AssertionError(f"Unsupported Gmail OAuth action: {action['type']}")

    assert raw_secret is not None
    assert export_bundle is not None

    inputs = [
        item for item in client.get("/inputs").json() if item["source"]["connector_id"] == "gmail"
    ]
    drafts = [
        item
        for item in client.get("/drafts?status=pending_review").json()
        if item["traceability"].get("provider_message_id")
    ]
    assert len(inputs) == case["expected"]["input_count"]
    assert len(drafts) == case["expected"]["draft_count"]
    assert len(client.get("/work-items").json()) == case["expected"]["work_item_count"]
    assert inputs[0]["source"]["provider_event_id"] == case["expected"]["input_provider_event_id"]
    assert drafts[0]["title"]["value"] == case["expected"]["draft_title"]
    assert len(drafts[0]["source_input_ids"]) == 1
    input_row = next(
        item for item in inputs if item["input_id"] == drafts[0]["source_input_ids"][0]
    )
    assert (
        len(input_row["thread"]["previous_messages"]) == case["expected"]["previous_messages_count"]
    )

    logs_snapshot = json.dumps(client.get("/logs").json())
    export_snapshot = json.dumps(export_bundle)
    for sensitive_value in case["expected"]["sensitive_strings"]:
        assert sensitive_value not in logs_snapshot
        assert sensitive_value not in export_snapshot

    assert_log_stages(client, case["expected"].get("logs", {}).get("stages", []))


def run_connector_google_calendar_case(client: TestClient, case: dict) -> None:
    preconditions = case.get("preconditions", {})
    if preconditions.get("connect"):
        connect_response = client.post("/connectors/google-calendar/connect")
        assert connect_response.status_code == 200

    for key, value in preconditions.get("settings", {}).items():
        patch_response = client.patch(f"/settings/{key}", json={"value_json": value})
        assert patch_response.status_code == 200

    for action in case["actions"]:
        if action["type"] == "sync_google_calendar":
            sync_response = client.post("/connectors/instances/google_calendar:primary/sync-now")
            assert sync_response.status_code == 200
            assert sync_response.json()["outcome"] == "success"
        else:
            raise AssertionError(f"Unsupported Google Calendar connector action: {action['type']}")

    inputs = [
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "google_calendar"
    ]
    drafts = [
        item
        for item in client.get("/drafts?status=pending_review").json()
        if str(item["traceability"].get("provider_event_id", "")).startswith("gcal-stub-")
    ]
    work_items = [
        item
        for item in client.get("/work-items").json()
        if str(item["traceability"].get("provider_event_id", "")).startswith("gcal-stub-")
    ]
    assert len(inputs) == case["expected"]["input_count"]
    assert len(drafts) == case["expected"]["draft_count"]
    assert len(work_items) == case["expected"]["work_item_count"]

    if inputs:
        assert (
            inputs[0]["source"]["provider_event_id"] == case["expected"]["input_provider_event_id"]
        )
    if work_items:
        work_item = work_items[0]
        assert work_item["title"] == case["expected"]["work_item_title"]
        assert work_item["kind"] == case["expected"]["work_item_kind"]
        assert work_item["status"] == case["expected"]["work_item_status"]
        assert work_item["locked"] is case["expected"]["work_item_locked"]
        assert (
            case["expected"]["source_label_contains"] in work_item["traceability"]["source_label"]
        )
        assert case["expected"]["deep_link_contains"] in work_item["traceability"]["deep_link"]
    if drafts:
        draft = drafts[0]
        assert draft["title"]["value"] == case["expected"]["draft_title"]
        assert draft["candidate_kind"] == case["expected"]["draft_kind"]
        assert draft["status"] == case["expected"]["draft_status"]
        assert case["expected"]["source_label_contains"] in draft["traceability"]["source_label"]
        assert case["expected"]["deep_link_contains"] in draft["traceability"]["deep_link"]

    assert_log_stages(client, case["expected"].get("logs", {}).get("stages", []))


def run_data_sync_case(client: TestClient, case: dict) -> None:
    input_response = client.post("/inputs/manual", json=case["input"])
    assert input_response.status_code == 200
    input_id = input_response.json()["input_id"]

    draft = None
    work_item = None
    export_bundle = None

    for action in case["actions"]:
        if action["type"] == "analyze":
            analyze_response = client.post(f"/inputs/{input_id}/analyze")
            assert analyze_response.status_code == 200
            draft = analyze_response.json()
        elif action["type"] == "confirm":
            assert draft is not None
            confirm_response = client.post(f"/drafts/{draft['draft_id']}/confirm", json=action)
            assert confirm_response.status_code == 200
            work_item = confirm_response.json()
        elif action["type"] == "schedule_first_option":
            assert work_item is not None
            options_response = client.post(f"/work-items/{work_item['id']}/schedule-options")
            assert options_response.status_code == 200
            options = options_response.json()
            assert options
            schedule_response = client.post(
                f"/work-items/{work_item['id']}/schedule", json=options[0]
            )
            assert schedule_response.status_code == 200
        elif action["type"] == "patch_setting":
            patch_response = client.patch(
                f"/settings/{action['key']}", json={"value_json": action["value"]}
            )
            assert patch_response.status_code == 200
        elif action["type"] == "export_data":
            export_response = client.get("/data/export")
            assert export_response.status_code == 200
            export_bundle = export_response.json()
            assert (
                export_bundle["counts"]["schedule_blocks"]
                == case["expected"]["counts"]["schedule_blocks"]
            )
            assert (
                export_bundle["counts"]["confirmed_work_items"]
                == case["expected"]["counts"]["confirmed_work_items"]
            )
        elif action["type"] == "unschedule_first_block":
            blocks = client.get("/schedule-blocks").json()
            assert blocks
            unschedule_response = client.post(f"/schedule-blocks/{blocks[0]['id']}/unschedule")
            assert unschedule_response.status_code == 200
        elif action["type"] == "import_export_bundle":
            assert export_bundle is not None
            import_response = client.post("/data/import", json=export_bundle)
            assert import_response.status_code == 200
        else:
            raise AssertionError(f"Unsupported data sync action: {action['type']}")

    setting_row = next(
        item
        for item in client.get("/settings").json()
        if item["key"] == case["expected"]["setting_key"]
    )
    assert setting_row["value_json"] == case["expected"]["setting_value"]
    blocks = client.get("/schedule-blocks").json()
    assert len(blocks) == case["expected"]["schedule_block_count"]
    assert client.get("/work-items").json()[0]["status"] == case["expected"]["work_item_status"]

    assert_log_stages(client, case["expected"].get("logs", {}).get("stages", []))


def assert_log_stages(client: TestClient, expected_stages: list[str]) -> None:
    if not expected_stages:
        return
    logs = client.get("/logs").json()
    stages = {event["stage"] for event in logs}
    for expected_stage in expected_stages:
        assert expected_stage in stages


def assert_expected_canonical_input(
    client: TestClient, input_id: str, expected_input: dict | None
) -> None:
    if not expected_input:
        return
    input_row = client.get(f"/inputs/{input_id}").json()
    if "connector_id" in expected_input:
        assert input_row["source"]["connector_id"] == expected_input["connector_id"]
    if "source_label" in expected_input:
        assert input_row["traceability"]["source_label"] == expected_input["source_label"]
    if "traceability_level" in expected_input:
        assert (
            input_row["traceability"]["traceability_level"]
            == expected_input["traceability_level"]
        )
    if "raw_snapshot_ref_prefix" in expected_input:
        assert input_row["traceability"]["raw_snapshot_ref"].startswith(
            expected_input["raw_snapshot_ref_prefix"]
        )


def assert_expected_work_item(
    work_item: dict, expected_item: dict, *, input_id: str
) -> None:
    if "provenance_source" in expected_item:
        assert work_item["provenance"]["source"] == expected_item["provenance_source"]
    if expected_item.get("confirmed_at_present"):
        assert work_item["provenance"]["confirmed_at"]
    if expected_item.get("source_input_ids_match_input"):
        assert work_item["provenance"]["source_input_ids"] == [input_id]
    if "traceability_level" in expected_item:
        assert (
            work_item["traceability"]["traceability_level"]
            == expected_item["traceability_level"]
        )
    if "traceability_language" in expected_item:
        assert work_item["traceability"]["language"] == expected_item["traceability_language"]
    if expected_item.get("start_at_present"):
        assert work_item["start_at"] is not None
    if expected_item.get("end_at_present"):
        assert work_item["end_at"] is not None
