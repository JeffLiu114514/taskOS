from __future__ import annotations

import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, unquote

import httpx
import pytest
from fastapi.testclient import TestClient
from test_api import reset_db

from app.main import app
from app.security.secret_store import SecretReference, get_secret_store

REPO_ROOT = Path(__file__).resolve().parents[3]
TEST_SET_PATH = REPO_ROOT / ".local" / "generated-test-sets" / (
    "taskos-v01-google-live-simulated.json"
)
GENERATOR_PATH = REPO_ROOT / "scripts" / "generate_taskos_test_set.py"


def load_generated_suite() -> dict:
    if not TEST_SET_PATH.exists():
        subprocess.run([sys.executable, str(GENERATOR_PATH)], check=True, cwd=REPO_ROOT)
    return json.loads(TEST_SET_PATH.read_text(encoding="utf-8"))


GOOGLE_LIVE_SUITE = load_generated_suite()


@pytest.mark.parametrize("case", GOOGLE_LIVE_SUITE["cases"], ids=lambda case: case["id"])
def test_google_live_simulated_fixture_shapes(case: dict) -> None:
    fixtures = case["fixtures"]
    oauth = fixtures["oauth"]
    token = oauth["authorization_code_token"]
    assert {"access_token", "refresh_token", "expires_in", "scope", "token_type"} <= set(token)
    assert token["token_type"] == "Bearer"

    if case["kind"] == "gmail_live_simulation_flow":
        gmail = fixtures["gmail"]
        assert {"emailAddress", "historyId"} <= set(gmail["profile"])
        listing = gmail["messages_list"]
        assert isinstance(listing["messages"], list)
        for message_ref in listing["messages"]:
            assert {"id", "threadId"} <= set(message_ref)
            message = gmail["messages_get"][message_ref["id"]]
            assert {"id", "threadId", "internalDate", "payload"} <= set(message)
            assert isinstance(message["payload"].get("headers"), list)
    else:
        calendar = fixtures["google_calendar"]
        for entry in calendar["calendar_list"]["items"]:
            assert {"id", "summary", "accessRole"} <= set(entry)
        for events in calendar.get("events_by_calendar", {}).values():
            for event in events["items"]:
                assert {"id", "status", "summary", "start", "end"} <= set(event)
                assert "dateTime" in event["start"] or "date" in event["start"]
                assert "dateTime" in event["end"] or "date" in event["end"]
        if case["kind"] == "google_calendar_live_publish_flow":
            assert {"id", "htmlLink"} <= set(calendar["insert_response"])


@pytest.mark.parametrize("case", GOOGLE_LIVE_SUITE["cases"], ids=lambda case: case["id"])
def test_google_live_simulated_suite_replays(case: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    reset_db()
    provider_state = install_google_live_simulated_transport(monkeypatch, case)
    client = TestClient(app)

    if case["kind"] in {"gmail_live_simulation_flow", "google_calendar_live_simulation_flow"}:
        run_connector_actions(client, case)
    elif case["kind"] == "google_calendar_live_publish_flow":
        run_google_calendar_publish_actions(client, case, provider_state)
    else:
        raise AssertionError(f"Unsupported case kind: {case['kind']}")

    assert_google_live_expected_state(client, case, provider_state)


def install_google_live_simulated_transport(
    monkeypatch: pytest.MonkeyPatch, case: dict
) -> dict[str, list[dict[str, object]]]:
    state: dict[str, list[dict[str, object]]] = {
        "calendar_insert_payloads": [],
        "calendar_deleted_events": [],
    }
    fixtures = case["fixtures"]

    if "gmail" in fixtures:
        monkeypatch.setattr(
            "app.connectors.service._gmail_http_client",
            lambda timeout=20.0: httpx.Client(
                transport=httpx.MockTransport(build_gmail_handler(fixtures)),
                timeout=timeout,
            ),
        )

    if "google_calendar" in fixtures:
        monkeypatch.setattr(
            "app.connectors.service._google_calendar_http_client",
            lambda timeout=20.0: httpx.Client(
                transport=httpx.MockTransport(build_google_calendar_handler(fixtures, state)),
                timeout=timeout,
            ),
        )

    return state


def build_gmail_handler(fixtures: dict):
    oauth = fixtures["oauth"]
    gmail = fixtures["gmail"]

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and request.url.host == "oauth2.googleapis.com":
            form = dict(parse_qsl(request.content.decode()))
            if form.get("grant_type") == "authorization_code":
                assert form.get("code") == "auth-code-1"
                return httpx.Response(
                    200, json=oauth["authorization_code_token"], request=request
                )
            if form.get("grant_type") == "refresh_token":
                return httpx.Response(200, json=oauth["refresh_token"], request=request)

        if request.method == "GET" and path == "/gmail/v1/users/me/profile":
            assert request.headers.get("Authorization", "").startswith("Bearer ")
            return httpx.Response(200, json=gmail["profile"], request=request)

        if request.method == "GET" and path == "/gmail/v1/users/me/messages":
            return httpx.Response(200, json=gmail["messages_list"], request=request)

        if request.method == "GET" and path.startswith("/gmail/v1/users/me/messages/"):
            message_id = path.rsplit("/", 1)[1]
            return httpx.Response(200, json=gmail["messages_get"][message_id], request=request)

        if request.method == "GET" and path.startswith("/gmail/v1/users/me/threads/"):
            thread_id = path.rsplit("/", 1)[1]
            return httpx.Response(200, json=gmail["threads_get"][thread_id], request=request)

        raise AssertionError(f"Unexpected Gmail mock request: {request.method} {request.url}")

    return handler


def build_google_calendar_handler(fixtures: dict, state: dict[str, list[dict[str, object]]]):
    oauth = fixtures["oauth"]
    calendar = fixtures["google_calendar"]
    event_sequence_index: defaultdict[str, int] = defaultdict(int)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and request.url.host == "oauth2.googleapis.com":
            form = dict(parse_qsl(request.content.decode()))
            if form.get("grant_type") == "authorization_code":
                assert form.get("code") == "auth-code-1"
                return httpx.Response(
                    200, json=oauth["authorization_code_token"], request=request
                )
            if form.get("grant_type") == "refresh_token":
                return httpx.Response(200, json=oauth["refresh_token"], request=request)

        if request.method == "GET" and path == "/calendar/v3/users/me/calendarList":
            assert request.headers.get("Authorization", "").startswith("Bearer ")
            return httpx.Response(200, json=calendar["calendar_list"], request=request)

        if "/calendar/v3/calendars/" in path and "/events" in path:
            encoded = path.split("/calendar/v3/calendars/", 1)[1]
            calendar_segment, event_suffix = encoded.split("/events", 1)
            calendar_id = unquote(calendar_segment)

            if request.method == "GET" and event_suffix == "":
                sequence = calendar.get("events_by_calendar_sequence", {}).get(calendar_id)
                if sequence:
                    index = min(event_sequence_index[calendar_id], len(sequence) - 1)
                    event_sequence_index[calendar_id] += 1
                    return httpx.Response(200, json=sequence[index], request=request)
                events = calendar.get("events_by_calendar", {}).get(calendar_id, {"items": []})
                return httpx.Response(200, json=events, request=request)

            if request.method == "POST" and event_suffix == "":
                payload = json.loads(request.content.decode() or "{}")
                state["calendar_insert_payloads"].append(
                    {"calendar_id": calendar_id, "payload": payload}
                )
                return httpx.Response(200, json=calendar["insert_response"], request=request)

            if request.method == "DELETE" and event_suffix.startswith("/"):
                event_id = unquote(event_suffix.removeprefix("/"))
                state["calendar_deleted_events"].append(
                    {"calendar_id": calendar_id, "event_id": event_id}
                )
                return httpx.Response(204, request=request)

        raise AssertionError(
            f"Unexpected Google Calendar mock request: {request.method} {request.url}"
        )

    return handler


def run_connector_actions(client: TestClient, case: dict) -> None:
    session_ids: dict[str, str] = {}
    settings_applied = False

    for action in case["actions"]:
        if action["type"] not in {"oauth_start", "oauth_finish"} and not settings_applied:
            apply_case_settings(client, case)
            settings_applied = True
        run_connector_action(client, case, action, session_ids)


def run_connector_action(
    client: TestClient, case: dict, action: dict, session_ids: dict[str, str]
) -> None:
    action_type = action["type"]
    connector = action.get("connector")
    if action_type == "oauth_start":
        route = oauth_route(connector)
        response = client.post(
            f"/connectors/{route}/oauth/start",
            json={
                "client_id": action["client_id"],
                "client_secret": action.get("client_secret", ""),
                "login_hint": action.get("login_hint", ""),
            },
        )
        assert response.status_code == 200
        session_ids[connector] = response.json()["auth_session_id"]
    elif action_type == "oauth_finish":
        route = oauth_route(connector)
        response = client.post(
            f"/connectors/{route}/oauth/sessions/{session_ids[connector]}/finish",
            json={"code": action["code"]},
        )
        assert response.status_code == 200
        secret_key = (
            "/settings/sources.google_calendar.primary.secret_ref"
            if connector == "google_calendar"
            else "/settings/sources.gmail.personal.secret_ref"
        )
        case["_secret_ref"] = client.get(secret_key).json()["value_json"]
    elif action_type == "sync":
        response = client.post(f"/connectors/instances/{action['instance_id']}/sync-now")
        assert response.status_code == 200
        assert response.json()["outcome"] == "success"
    elif action_type == "export_data":
        response = client.get("/data/export")
        assert response.status_code == 200
        case["_export_bundle"] = response.json()
    elif action_type == "disconnect":
        route = "google-calendar" if connector == "google_calendar" else connector
        response = client.post(f"/connectors/{route}/disconnect")
        assert response.status_code == 200
    else:
        raise AssertionError(f"Unsupported connector action: {action_type}")


def run_google_calendar_publish_actions(
    client: TestClient, case: dict, provider_state: dict[str, list[dict[str, object]]]
) -> None:
    run_state: dict[str, object] = {}
    session_ids: dict[str, str] = {}
    settings_applied = False

    for action in case["actions"]:
        action_type = action["type"]
        if action_type in {"oauth_start", "oauth_finish"}:
            run_connector_action(client, case, action, session_ids)
        elif action_type == "analyze":
            if not settings_applied:
                apply_case_settings(client, case)
                settings_applied = True
            input_response = client.post("/inputs/manual", json=case["input"])
            assert input_response.status_code == 200
            input_id = input_response.json()["input_id"]
            draft_response = client.post(f"/inputs/{input_id}/analyze")
            assert draft_response.status_code == 200
            run_state["draft"] = draft_response.json()
        elif action_type == "confirm":
            draft = run_state["draft"]
            response = client.post(f"/drafts/{draft['draft_id']}/confirm", json=action)
            assert response.status_code == 200
            run_state["work_item"] = response.json()
        elif action_type == "schedule_first_option":
            work_item = run_state["work_item"]
            options_response = client.post(f"/work-items/{work_item['id']}/schedule-options")
            assert options_response.status_code == 200
            options = options_response.json()
            assert options
            response = client.post(f"/work-items/{work_item['id']}/schedule", json=options[0])
            assert response.status_code == 200
            run_state["schedule_block"] = response.json()
        elif action_type == "publish_schedule_block":
            block = run_state["schedule_block"]
            response = client.post(f"/schedule-blocks/{block['id']}/publish")
            assert response.status_code == 200
            run_state["published_block"] = response.json()
        elif action_type == "unpublish_schedule_block":
            block = run_state["published_block"]
            response = client.post(f"/schedule-blocks/{block['id']}/unpublish")
            assert response.status_code == 200
            run_state["unpublished_block"] = response.json()
        else:
            raise AssertionError(f"Unsupported publish action: {action_type}")

    case["_run_state"] = run_state
    assert provider_state["calendar_insert_payloads"]


def apply_case_settings(client: TestClient, case: dict) -> None:
    for key, value in case.get("preconditions", {}).get("settings", {}).items():
        patch_response = client.patch(f"/settings/{key}", json={"value_json": value})
        assert patch_response.status_code == 200


def oauth_route(connector: str) -> str:
    if connector == "google_calendar":
        return "google-calendar"
    if connector == "gmail":
        return "gmail"
    raise AssertionError(f"Unsupported OAuth connector: {connector}")


def assert_google_live_expected_state(
    client: TestClient, case: dict, provider_state: dict[str, list[dict[str, object]]]
) -> None:
    expected = case["expected"]
    if case["kind"] == "gmail_live_simulation_flow":
        assert_gmail_expected_state(client, case, expected)
    elif case["kind"] == "google_calendar_live_simulation_flow":
        assert_google_calendar_expected_state(client, expected)
    elif case["kind"] == "google_calendar_live_publish_flow":
        assert_google_calendar_publish_expected_state(case, expected, provider_state)

    logs_snapshot = json.dumps(client.get("/logs").json())
    export_snapshot = json.dumps(case.get("_export_bundle", {}))
    secret_ref_snapshot = json.dumps(case.get("_secret_ref", {}))
    for sensitive_value in expected.get("sensitive_strings", []):
        assert sensitive_value not in logs_snapshot
        assert sensitive_value not in export_snapshot
        assert sensitive_value not in secret_ref_snapshot


def assert_gmail_expected_state(client: TestClient, case: dict, expected: dict) -> None:
    auth_state = client.get("/settings/sources.gmail.personal.auth_state").json()["value_json"]
    assert auth_state == expected["auth_state"]
    account_email = client.get("/settings/sources.gmail.personal.account_email").json()[
        "value_json"
    ]
    assert account_email == expected["account_email"]
    assert client.get("/settings/sources.gmail.personal.secret_ref").json()["value_json"] is None

    inputs = [
        item for item in client.get("/inputs").json() if item["source"]["connector_id"] == "gmail"
    ]
    drafts = [
        item
        for item in client.get("/drafts?status=pending_review").json()
        if item["traceability"].get("provider_message_id") == expected["provider_message_id"]
    ]
    assert len(inputs) == expected["input_count"]
    assert len(drafts) == expected["draft_count"]
    assert drafts[0]["title"]["value"] == expected["draft_title"]
    assert inputs[0]["source"]["provider_event_id"] == expected["provider_message_id"]
    assert len(inputs[0]["thread"]["previous_messages"]) == expected["previous_messages_count"]

    secret_ref = case.get("_secret_ref")
    if secret_ref is not None:
        assert get_secret_store().get(SecretReference(**secret_ref)) is None


def assert_google_calendar_expected_state(client: TestClient, expected: dict) -> None:
    if "auth_state" in expected:
        auth_state = client.get(
            "/settings/sources.google_calendar.primary.auth_state"
        ).json()["value_json"]
        assert auth_state == expected["auth_state"]
    if "account_email" in expected:
        account_email = client.get(
            "/settings/sources.google_calendar.primary.account_email"
        ).json()["value_json"]
        assert account_email == expected["account_email"]

    if "available_calendar_ids" in expected:
        available = client.get(
            "/settings/sources.google_calendar.primary.available_calendars"
        ).json()["value_json"]
        assert [item["id"] for item in available] == expected["available_calendar_ids"]
        assert (
            client.get("/settings/sources.google_calendar.primary.read_calendars").json()[
                "value_json"
            ]
            == expected["read_calendars"]
        )
        assert (
            client.get(
                "/settings/sources.google_calendar.primary.default_write_calendar"
            ).json()["value_json"]
            == expected["default_write_calendar"]
        )

    inputs = [
        item
        for item in client.get("/inputs").json()
        if item["source"]["connector_id"] == "google_calendar"
    ]
    work_items = [
        item
        for item in client.get("/work-items").json()
        if item["provenance"].get("source") == "google_calendar_sync"
    ]
    drafts = [
        item
        for item in client.get("/drafts?status=pending_review").json()
        if item["traceability"].get("provider_event_id")
    ]

    if "input_count" in expected:
        assert len(inputs) == expected["input_count"]
        assert len(work_items) == expected["work_item_count"]
        assert len(drafts) == expected["draft_count"]

    if "work_item" in expected:
        assert len(work_items) == 1
        work_item = work_items[0]
        expected_item = expected["work_item"]
        assert work_item["kind"] == expected_item["kind"]
        assert work_item["title"] == expected_item["title"]
        assert work_item["locked"] is expected_item["locked"]
        assert work_item["traceability"]["provider_event_id"] == expected_item["provider_event_id"]
        assert (
            work_item["payload"]["external_calendar"]["calendar_id"]
            == expected_item["calendar_id"]
        )
        if "source_label_contains" in expected_item:
            assert expected_item["source_label_contains"] in work_item["traceability"][
                "source_label"
            ]

    if "draft" in expected:
        assert len(drafts) == 1
        draft = drafts[0]
        expected_draft = expected["draft"]
        assert draft["candidate_kind"] == expected_draft["candidate_kind"]
        assert draft["title"]["value"] == expected_draft["title"]
        assert draft["traceability"]["provider_event_id"] == expected_draft["provider_event_id"]
        assert draft["traceability"]["calendar_id"] == expected_draft["calendar_id"]
        assert expected_draft["source_label_contains"] in draft["traceability"]["source_label"]

    if "secret_ref" in expected and expected["secret_ref"] is None:
        assert (
            client.get("/settings/sources.google_calendar.primary.secret_ref").json()[
                "value_json"
            ]
            is None
        )
    if "available_calendars" in expected:
        assert (
            client.get("/settings/sources.google_calendar.primary.available_calendars").json()[
                "value_json"
            ]
            == expected["available_calendars"]
        )


def assert_google_calendar_publish_expected_state(
    case: dict,
    expected: dict,
    provider_state: dict[str, list[dict[str, object]]],
) -> None:
    published = case["_run_state"]["published_block"]
    external_calendar = published["payload"]["external_calendar"]
    assert external_calendar["mode"] == expected["published_mode"]
    assert external_calendar["calendar_id"] == expected["published_calendar_id"]
    assert external_calendar["external_event_id"] == expected["published_external_event_id"]

    assert len(provider_state["calendar_insert_payloads"]) == 1
    insert = provider_state["calendar_insert_payloads"][0]
    assert insert["calendar_id"] == expected["published_calendar_id"]
    assert insert["payload"]["summary"] == expected["insert_payload"]["summary"]
    assert bool(insert["payload"]["start"].get("dateTime")) is expected["insert_payload"][
        "has_start_date_time"
    ]
    assert bool(insert["payload"]["end"].get("dateTime")) is expected["insert_payload"][
        "has_end_date_time"
    ]

    assert provider_state["calendar_deleted_events"] == [expected["deleted_event"]]
    unpublished = case["_run_state"]["unpublished_block"]
    assert unpublished["payload"] == expected["after_unpublish_payload"]
