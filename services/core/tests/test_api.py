from __future__ import annotations

import json

from fastapi.testclient import TestClient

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
from app.logs.service import write_log
from app.main import app


def reset_db() -> None:
    init_db()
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
            "source_label": "Manual Capture",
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


def test_settings_manual_and_preference_chat() -> None:
    reset_db()
    client = TestClient(app)

    settings_response = client.get("/settings")
    assert settings_response.status_code == 200

    meta_response = client.get("/settings/meta")
    assert meta_response.status_code == 200
    meta = meta_response.json()
    assert meta["vault_path"]
    assert meta["db_path"].endswith("taskos.dev.sqlite") or meta["db_path"].endswith("taskos.sqlite")
    assert any(item["key"] == "automation.auto_generate_drafts" for item in settings_response.json())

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

    help_response = client.get("/help/tooltips")
    assert help_response.status_code == 200
    help_keys = {entry["key"] for entry in help_response.json()}
    assert "automation.auto_generate_drafts" in help_keys
    assert "privacy.raw_snapshot_retention_days" in help_keys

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

    logs = client.get("/logs?stage=connector_polling_failed")
    assert logs.status_code == 200
    assert logs.json()


def test_logs_filters_and_export_bundle_are_redacted() -> None:
    reset_db()
    client = TestClient(app)

    input_response = client.post(
        "/inputs/manual",
        json={
            "raw_text": "Prepare the launch checklist by Friday.",
            "source_label": "Manual Capture",
            "language": "en-US",
        },
    )
    assert input_response.status_code == 200
    input_id = input_response.json()["input_id"]

    draft = client.post(f"/inputs/{input_id}/analyze").json()
    confirm_response = client.post(
        f"/drafts/{draft['draft_id']}/confirm",
        json={"kind": "task", "title": "Launch checklist", "estimated_duration_min": 60},
    )
    assert confirm_response.status_code == 200
    work_item = confirm_response.json()

    enable_response = client.patch(
        "/connectors/instances/gmail:personal",
        json={"enabled": True, "polling_interval_min": 10},
    )
    assert enable_response.status_code == 200
    client.post("/connectors/instances/gmail:personal/sync-now")

    with SessionLocal() as db:
        write_log(
            db,
            severity="error",
            stage="connector_auth_token_expired",
            message="Gmail token expired",
            related_ids={
                "connector_instance_id": "gmail:personal",
                "work_item_id": work_item["id"],
            },
            details={
                "connector_id": "gmail",
                "access_token": "secret-value",
                "note": "refresh_token expired",
            },
        )

    related_logs = client.get(f"/logs?related_id={work_item['id']}")
    assert related_logs.status_code == 200
    related_stages = {event["stage"] for event in related_logs.json()}
    assert "draft_confirmed" in related_stages
    assert "connector_auth_token_expired" in related_stages

    connector_logs = client.get("/logs?connector_id=gmail")
    assert connector_logs.status_code == 200
    connector_stages = {event["stage"] for event in connector_logs.json()}
    assert "connector_polling_failed" in connector_stages
    assert "connector_auth_token_expired" in connector_stages

    bundle_response = client.get("/logs/export?connector_id=gmail")
    assert bundle_response.status_code == 200
    bundle = bundle_response.json()
    assert bundle["connector_status"]
    assert any(item["connector_id"] == "gmail" for item in bundle["connector_status"])
    exported_log = next(event for event in bundle["logs"] if event["stage"] == "connector_auth_token_expired")
    assert exported_log["details_json"]["access_token"] == "[REDACTED]"
    assert exported_log["details_json"]["note"] == "[REDACTED]"
    assert "secret-value" not in json.dumps(bundle)
