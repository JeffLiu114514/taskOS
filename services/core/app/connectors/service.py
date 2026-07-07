from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.connectors.manifests import CONNECTOR_MANIFESTS, DEFAULT_CONNECTOR_INSTANCES
from app.core.errors import TaskOSError
from app.db.models import (
    CanonicalInputModel,
    ConfirmedWorkItemModel,
    ConnectorInstanceModel,
    SettingModel,
    WorkItemDraftModel,
)
from app.domain.schemas import (
    CanonicalInput,
    ConnectorConnectionRequest,
    ConnectorConnectionResult,
    ConnectorInstance,
    ConnectorInstanceUpdateRequest,
    ConnectorManifest,
    ConnectorStatus,
    ConnectorSyncResult,
    DurationEstimate,
    ValueWithConfidence,
    WorkItemDraft,
)
from app.logs.service import write_log
from app.settings.service import ensure_default_settings

CONNECTOR_INSTANCE_IDS = {
    "gmail": "gmail:personal",
    "google_calendar": "google_calendar:primary",
}
CONNECTOR_SOURCE_PREFIXES = {
    "gmail:personal": "sources.gmail.personal",
    "google_calendar:primary": "sources.google_calendar.primary",
}
DEFAULT_SOURCE_EMAILS = {
    "gmail": "local-placeholder@gmail.local",
    "google_calendar": "local-calendar@taskos.local",
}
GMAIL_CONNECTOR_ID = "gmail"
GMAIL_INSTANCE_ID = "gmail:personal"
GMAIL_SOURCE_PREFIX = "sources.gmail.personal"
GOOGLE_CALENDAR_CONNECTOR_ID = "google_calendar"
GOOGLE_CALENDAR_INSTANCE_ID = "google_calendar:primary"
GOOGLE_CALENDAR_SOURCE_PREFIX = "sources.google_calendar.primary"


@dataclass
class GmailStubMessage:
    external_message_id: str
    thread_id: str
    label: str
    subject: str
    task_title: str
    sender_name: str
    sender_email: str
    received_at: datetime
    deadline_at: datetime
    deep_link: str
    raw_text: str
    normalized_text: str
    provider_revision: str
    previous_messages: list[dict[str, str]]
    priority_score: int


@dataclass
class GoogleCalendarStubItem:
    external_event_id: str
    calendar_id: str
    title: str
    start_at: datetime
    end_at: datetime
    deep_link: str
    raw_text: str
    provider_revision: str


def list_connector_manifests() -> list[ConnectorManifest]:
    return [ConnectorManifest.model_validate(item) for item in CONNECTOR_MANIFESTS]


def ensure_connector_instances(db: Session) -> None:
    payloads = [
        {
            "id": payload["id"],
            "connector_id": payload["connector_id"],
            "account_label": payload["account_label"],
            "enabled": payload["enabled"],
            "polling_interval_min": payload["polling_interval_min"],
            "last_sync_at": None,
            "last_error": None,
            "updated_at": datetime.utcnow(),
        }
        for payload in DEFAULT_CONNECTOR_INSTANCES
    ]
    if not payloads:
        return
    statement = sqlite_insert(ConnectorInstanceModel).values(payloads)
    statement = statement.on_conflict_do_nothing(index_elements=["id"])
    db.execute(statement)
    db.commit()


def list_connector_instances(db: Session) -> list[ConnectorInstance]:
    ensure_connector_instances(db)
    rows = (
        db.query(ConnectorInstanceModel)
        .order_by(
            ConnectorInstanceModel.connector_id.asc(), ConnectorInstanceModel.account_label.asc()
        )
        .all()
    )
    return [_serialize_instance(row) for row in rows]


def list_connector_status(db: Session) -> list[ConnectorStatus]:
    ensure_connector_instances(db)
    instances = list_connector_instances(db)
    by_connector: dict[str, list[ConnectorInstance]] = {}
    for instance in instances:
        by_connector.setdefault(instance.connector_id, []).append(instance)

    statuses: list[ConnectorStatus] = []
    for manifest in list_connector_manifests():
        related = by_connector.get(manifest.connector_id, [])
        if any(item.last_error for item in related):
            status_value = "error"
        elif any(item.enabled for item in related):
            status_value = "enabled"
        else:
            status_value = "disabled"
        last_sync_at = max(
            (item.last_sync_at for item in related if item.last_sync_at), default=None
        )
        last_error = next((item.last_error for item in related if item.last_error), None)
        statuses.append(
            ConnectorStatus(
                connector_id=manifest.connector_id,
                display_name=manifest.display_name,
                status=status_value,
                last_sync_at=last_sync_at,
                last_error=last_error,
            )
        )
    return statuses


def update_connector_instance(
    db: Session,
    instance_id: str,
    body: ConnectorInstanceUpdateRequest,
) -> ConnectorInstance:
    ensure_connector_instances(db)
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(
            f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance"
        )
    if body.enabled is not None:
        row.enabled = body.enabled
        row.last_error = None
    if body.polling_interval_min is not None:
        if body.polling_interval_min <= 0:
            raise TaskOSError("Polling interval must be positive", 400, "invalid_polling_interval")
        row.polling_interval_min = body.polling_interval_min
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _serialize_instance(row)


def connect_connector(
    db: Session,
    connector_id: str,
    body: ConnectorConnectionRequest | None = None,
) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = _get_default_instance(db, connector_id)
    prefix = _get_source_prefix(row.id)
    account_email = (
        body.account_email.strip() if body and body.account_email else ""
    ) or DEFAULT_SOURCE_EMAILS[connector_id]
    _upsert_setting(db, f"{prefix}.auth_state", "stub_connected")
    _upsert_setting(db, f"{prefix}.account_email", account_email)
    row.enabled = True
    row.last_error = None
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="connector_auth_connected",
        message="Connector connected via local stub flow",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id, "account_email": account_email},
    )
    return ConnectorConnectionResult(
        instance=_serialize_instance(row),
        auth_state="stub_connected",
        account_email=account_email,
        message="Local placeholder connected. Real OAuth is not configured in this build.",
    )


def disconnect_connector(db: Session, connector_id: str) -> ConnectorConnectionResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = _get_default_instance(db, connector_id)
    prefix = _get_source_prefix(row.id)
    _upsert_setting(db, f"{prefix}.auth_state", "disconnected")
    _upsert_setting(db, f"{prefix}.account_email", "")
    row.enabled = False
    row.last_error = None
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="info",
        stage="connector_auth_disconnected",
        message="Connector disconnected",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id},
    )
    return ConnectorConnectionResult(
        instance=_serialize_instance(row),
        auth_state="disconnected",
        account_email=None,
        message="Connector disconnected. Real OAuth tokens were never created in this local stub flow.",
    )


def sync_connector_instance(db: Session, instance_id: str) -> ConnectorSyncResult:
    ensure_default_settings(db)
    ensure_connector_instances(db)
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(
            f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance"
        )

    write_log(
        db,
        severity="info",
        stage="connector_polling_started",
        message="Connector sync started",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id},
    )

    row.last_sync_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()

    if not row.enabled:
        row.last_error = "Connector is disabled. Enable it before running sync-now."
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="warning",
            stage="connector_polling_failed",
            message="Connector sync skipped because the connector is disabled",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="error",
            message=row.last_error,
        )

    if row.connector_id == "manual":
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Manual source sync completed without polling",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="Manual source does not require polling.",
        )

    if row.connector_id == GMAIL_CONNECTOR_ID:
        return _sync_gmail_stub(db, row)

    if row.connector_id == GOOGLE_CALENDAR_CONNECTOR_ID:
        return _sync_google_calendar_stub(db, row)

    row.last_error = "OAuth connection not configured yet."
    db.commit()
    db.refresh(row)
    write_log(
        db,
        severity="warning",
        stage="connector_polling_failed",
        message="Connector sync failed because the connector is not configured",
        related_ids={"connector_instance_id": row.id},
        details={"connector_id": row.connector_id},
    )
    return ConnectorSyncResult(
        instance=_serialize_instance(row),
        outcome="error",
        message=row.last_error,
    )


def _sync_gmail_stub(
    db: Session,
    row: ConnectorInstanceModel,
) -> ConnectorSyncResult:
    auth_state = str(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.auth_state", "disconnected")
    )
    if auth_state != "stub_connected":
        row.last_error = "OAuth connection not configured yet."
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="warning",
            stage="connector_polling_failed",
            message="Connector sync failed because the connector is not configured",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="error",
            message=row.last_error,
        )

    account_email = (
        str(
            get_setting_value_or_default(
                db,
                f"{GMAIL_SOURCE_PREFIX}.account_email",
                DEFAULT_SOURCE_EMAILS[GMAIL_CONNECTOR_ID],
            )
        ).strip()
        or DEFAULT_SOURCE_EMAILS[GMAIL_CONNECTOR_ID]
    )
    include_labels = get_setting_value_or_default(
        db, f"{GMAIL_SOURCE_PREFIX}.include_labels", ["INBOX"]
    )
    exclude_labels = get_setting_value_or_default(
        db, f"{GMAIL_SOURCE_PREFIX}.exclude_labels", ["SPAM", "TRASH"]
    )
    if not isinstance(include_labels, list):
        include_labels = ["INBOX"]
    if not isinstance(exclude_labels, list):
        exclude_labels = ["SPAM", "TRASH"]

    selected_labels = [str(item).strip() for item in include_labels if str(item).strip()]
    excluded = {str(item).strip().lower() for item in exclude_labels if str(item).strip()}
    selected_labels = [label for label in selected_labels if label.lower() not in excluded]
    if not selected_labels:
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Gmail sync skipped because no labels are selected",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="No Gmail labels are selected for sync.",
        )

    fetch_thread_context = bool(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.fetch_thread_context", True)
    )
    source_auto_drafts = bool(
        get_setting_value_or_default(db, f"{GMAIL_SOURCE_PREFIX}.auto_generate_drafts", True)
    )
    global_auto_drafts = bool(
        get_setting_value_or_default(db, "automation.auto_generate_drafts", True)
    )
    create_drafts = source_auto_drafts and global_auto_drafts

    items = _build_gmail_stub_messages(selected_labels, fetch_thread_context)
    created_inputs = 0
    updated_inputs = 0
    created_drafts = 0
    updated_drafts = 0

    for item in items:
        input_id, input_created = _upsert_gmail_input(db, row.id, account_email, item)
        if input_created:
            created_inputs += 1
        else:
            updated_inputs += 1

        write_log(
            db,
            severity="info",
            stage="gmail_input_upserted",
            message="Gmail message captured into canonical input",
            related_ids={"connector_instance_id": row.id, "input_id": input_id},
            details={
                "connector_id": row.connector_id,
                "label": item.label,
                "external_message_id": item.external_message_id,
            },
        )
        if not create_drafts:
            continue

        _, draft_created = _upsert_gmail_draft(db, input_id, item)
        if draft_created:
            created_drafts += 1
        else:
            updated_drafts += 1
        write_log(
            db,
            severity="info",
            stage="gmail_draft_upserted",
            message="Gmail message imported into Inbox review",
            related_ids={"connector_instance_id": row.id, "input_id": input_id},
            details={
                "connector_id": row.connector_id,
                "label": item.label,
                "external_message_id": item.external_message_id,
            },
        )

    row.last_error = None
    db.commit()
    db.refresh(row)
    details = {
        "connector_id": row.connector_id,
        "import_mode": "draft_review" if create_drafts else "canonical_input_only",
        "created_inputs": created_inputs,
        "updated_inputs": updated_inputs,
        "created_drafts": created_drafts,
        "updated_drafts": updated_drafts,
        "selected_labels": selected_labels,
        "fetch_thread_context": fetch_thread_context,
    }
    write_log(
        db,
        severity="info",
        stage="connector_polling_completed",
        message="Gmail sync completed",
        related_ids={"connector_instance_id": row.id},
        details=details,
    )
    if create_drafts:
        message = f"Created {created_drafts} Gmail Inbox drafts and updated {updated_drafts}."
    else:
        message = (
            f"Captured {created_inputs} Gmail inputs and updated {updated_inputs} without drafts."
        )
    return ConnectorSyncResult(
        instance=_serialize_instance(row),
        outcome="success",
        message=message,
    )


def _sync_google_calendar_stub(
    db: Session,
    row: ConnectorInstanceModel,
) -> ConnectorSyncResult:
    auth_state = str(
        get_setting_value_or_default(
            db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.auth_state", "disconnected"
        )
    )
    if auth_state != "stub_connected":
        row.last_error = "OAuth connection not configured yet."
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="warning",
            stage="connector_polling_failed",
            message="Connector sync failed because the connector is not configured",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="error",
            message=row.last_error,
        )

    account_email = (
        str(
            get_setting_value_or_default(
                db,
                f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.account_email",
                DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID],
            )
        ).strip()
        or DEFAULT_SOURCE_EMAILS[GOOGLE_CALENDAR_CONNECTOR_ID]
    )
    read_calendars = get_setting_value_or_default(
        db, f"{GOOGLE_CALENDAR_SOURCE_PREFIX}.read_calendars", ["primary"]
    )
    if not isinstance(read_calendars, list):
        read_calendars = ["primary"]
    selected_calendars = [str(item).strip() for item in read_calendars if str(item).strip()]
    if not selected_calendars:
        row.last_error = None
        db.commit()
        db.refresh(row)
        write_log(
            db,
            severity="info",
            stage="connector_polling_completed",
            message="Google Calendar sync skipped because no calendars are selected",
            related_ids={"connector_instance_id": row.id},
            details={"connector_id": row.connector_id},
        )
        return ConnectorSyncResult(
            instance=_serialize_instance(row),
            outcome="noop",
            message="No Google Calendar sources are selected for import.",
        )

    auto_import = bool(
        get_setting_value_or_default(db, "calendar.auto_import_calendar_items", True)
    )
    locked_default = bool(
        get_setting_value_or_default(db, "calendar.external_events_locked_by_default", True)
    )
    items = _build_google_calendar_stub_items(selected_calendars)

    created_events = 0
    updated_events = 0
    created_drafts = 0
    updated_drafts = 0

    for item in items:
        input_id = _upsert_google_calendar_input(db, row.id, account_email, item)
        if auto_import:
            _, created = _upsert_google_calendar_work_item(
                db,
                row.id,
                account_email,
                input_id,
                item,
                locked_default,
            )
            if created:
                created_events += 1
            else:
                updated_events += 1
            _mark_google_calendar_draft_confirmed(db, item.external_event_id)
            write_log(
                db,
                severity="info",
                stage="calendar_import_upserted",
                message="Google Calendar event imported into confirmed work items",
                related_ids={"connector_instance_id": row.id, "input_id": input_id},
                details={
                    "connector_id": row.connector_id,
                    "calendar_id": item.calendar_id,
                    "external_event_id": item.external_event_id,
                },
            )
        else:
            _, created = _upsert_google_calendar_draft(db, input_id, item)
            if created:
                created_drafts += 1
            else:
                updated_drafts += 1
            write_log(
                db,
                severity="info",
                stage="calendar_draft_upserted",
                message="Google Calendar event imported into Inbox review",
                related_ids={"connector_instance_id": row.id, "input_id": input_id},
                details={
                    "connector_id": row.connector_id,
                    "calendar_id": item.calendar_id,
                    "external_event_id": item.external_event_id,
                },
            )

    row.last_error = None
    db.commit()
    db.refresh(row)
    details = {
        "connector_id": row.connector_id,
        "import_mode": "confirmed_work_item" if auto_import else "draft_review",
        "created_events": created_events,
        "updated_events": updated_events,
        "created_drafts": created_drafts,
        "updated_drafts": updated_drafts,
        "selected_calendars": selected_calendars,
    }
    write_log(
        db,
        severity="info",
        stage="connector_polling_completed",
        message="Google Calendar sync completed",
        related_ids={"connector_instance_id": row.id},
        details=details,
    )
    if auto_import:
        message = (
            f"Imported {created_events} new Google Calendar events and updated {updated_events}."
        )
    else:
        message = (
            f"Created {created_drafts} Google Calendar Inbox drafts and updated {updated_drafts}."
        )
    return ConnectorSyncResult(
        instance=_serialize_instance(row), outcome="success", message=message
    )


def _build_gmail_stub_messages(
    selected_labels: list[str],
    fetch_thread_context: bool,
) -> list[GmailStubMessage]:
    reference = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    items: list[GmailStubMessage] = []
    for index, label in enumerate(selected_labels[:2]):
        label_display = _format_calendar_label(label)
        sender_name = f"Client {label_display}"
        sender_email = f"{label.lower().replace('_', '-').replace(' ', '-')}@example.test"
        subject = f"{label_display} vendor renewal"
        task_title = f"Reply to {label_display} vendor renewal"
        received_at = reference - timedelta(hours=index + 1)
        deadline_at = (reference + timedelta(days=index + 2)).replace(hour=17)
        previous_messages = (
            [
                {
                    "sender": sender_name,
                    "snippet": f"Initial request for the {label_display} vendor renewal summary.",
                },
                {
                    "sender": "You",
                    "snippet": "Acknowledged and asked for the latest budget assumptions.",
                },
            ]
            if fetch_thread_context
            else []
        )
        context_suffix = (
            " Thread context includes the previous request and your latest acknowledgement."
            if fetch_thread_context
            else ""
        )
        raw_text = (
            f"{sender_name} asked you to send the {label_display} vendor renewal summary by Friday 17:00. "
            "Confirm the budget assumptions and reply with the final note."
        )
        normalized_text = raw_text + context_suffix
        external_message_id = f"gmail-stub-{index}"
        thread_id = f"gmail-thread-{index}"
        deep_link = f"https://mail.google.com/mail/u/0/#inbox/{thread_id}"
        priority_score = (
            78 if any(token in label.lower() for token in ("vip", "star", "important")) else 62
        )
        provider_revision = (
            f"{label}:{fetch_thread_context}:{subject}:{deadline_at.isoformat()}:{priority_score}"
        )
        items.append(
            GmailStubMessage(
                external_message_id=external_message_id,
                thread_id=thread_id,
                label=label,
                subject=subject,
                task_title=task_title,
                sender_name=sender_name,
                sender_email=sender_email,
                received_at=received_at,
                deadline_at=deadline_at,
                deep_link=deep_link,
                raw_text=raw_text,
                normalized_text=normalized_text,
                provider_revision=provider_revision,
                previous_messages=previous_messages,
                priority_score=priority_score,
            )
        )
    return items


def _build_google_calendar_stub_items(
    selected_calendars: list[str],
) -> list[GoogleCalendarStubItem]:
    reference = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    base_day = reference + timedelta(days=1)
    items: list[GoogleCalendarStubItem] = []
    for index, calendar_id in enumerate(selected_calendars[:2]):
        start_at = base_day + timedelta(days=index)
        start_at = start_at.replace(hour=10 + index * 3)
        duration_minutes = 60 if index == 0 else 90
        end_at = start_at + timedelta(minutes=duration_minutes)
        label = _format_calendar_label(calendar_id)
        title = f"{label} sync review"
        external_event_id = f"gcal-stub-{index}"
        raw_text = f"{title} imported from Google Calendar ({calendar_id})."
        provider_revision = f"{calendar_id}:{start_at.isoformat()}:{end_at.isoformat()}:{title}"
        deep_link = f"https://calendar.google.com/calendar/u/0/r/eventedit/{external_event_id}"
        items.append(
            GoogleCalendarStubItem(
                external_event_id=external_event_id,
                calendar_id=calendar_id,
                title=title,
                start_at=start_at,
                end_at=end_at,
                deep_link=deep_link,
                raw_text=raw_text,
                provider_revision=provider_revision,
            )
        )
    return items


def _upsert_gmail_input(
    db: Session,
    connector_instance_id: str,
    account_email: str,
    item: GmailStubMessage,
) -> tuple[str, bool]:
    existing = _find_gmail_input(db, item.external_message_id)
    input_id = existing.id if existing is not None else str(uuid4())
    now_iso = datetime.utcnow().isoformat()
    payload = CanonicalInput(
        input_id=input_id,
        source={
            "connector_id": GMAIL_CONNECTOR_ID,
            "connector_instance_id": connector_instance_id,
            "account_id": account_email,
            "provider": "gmail",
            "source_type": "email_message",
            "capture_mode": "polling",
            "provider_event_id": item.external_message_id,
            "provider_revision": item.provider_revision,
            "provider_thread_id": item.thread_id,
            "labels": [item.label],
        },
        visibility={
            "text_fidelity": "full_text",
            "thread_fidelity": "full_thread" if item.previous_messages else "single_message",
            "identity_fidelity": "sender_visible",
            "time_fidelity": "provider_message",
            "deep_link_available": True,
            "raw_payload_available": True,
            "traceability_level": "full",
            "limitations": [],
        },
        content={
            "normalized_text": item.normalized_text,
            "raw_text_snapshot": item.raw_text,
            "language": "en-US",
            "content_format": "email_text",
        },
        source_identity={
            "sender_display_name": item.sender_name,
            "sender_id": item.sender_email,
            "recipients": [account_email],
            "is_directed_to_user": True,
        },
        time={
            "occurred_at": item.received_at.isoformat(),
            "received_at": now_iso,
            "timezone": "local",
        },
        thread={
            "thread_id": item.thread_id,
            "thread_title": item.subject,
            "previous_messages": item.previous_messages,
        },
        attachments=[],
        traceability={
            "deep_link": item.deep_link,
            "source_label": f"Gmail / {item.sender_name} / {item.subject}",
            "raw_snapshot_ref": f"gmail/{item.external_message_id}",
            "evidence_available": True,
            "traceability_level": "full",
            "provider_message_id": item.external_message_id,
            "provider_thread_id": item.thread_id,
            "label": item.label,
        },
    )
    if existing is None:
        db.add(CanonicalInputModel(id=input_id, payload_json=payload.model_dump(mode="json")))
    else:
        existing.payload_json = payload.model_dump(mode="json")
    db.commit()
    return input_id, existing is None


def _upsert_google_calendar_input(
    db: Session,
    connector_instance_id: str,
    account_email: str,
    item: GoogleCalendarStubItem,
) -> str:
    existing = _find_google_calendar_input(db, item.external_event_id)
    input_id = existing.id if existing is not None else str(uuid4())
    now_iso = datetime.utcnow().isoformat()
    payload = CanonicalInput(
        input_id=input_id,
        source={
            "connector_id": GOOGLE_CALENDAR_CONNECTOR_ID,
            "connector_instance_id": connector_instance_id,
            "account_id": account_email,
            "provider": "google_calendar",
            "source_type": "calendar_event",
            "capture_mode": "polling",
            "provider_event_id": item.external_event_id,
            "provider_revision": item.provider_revision,
        },
        visibility={
            "text_fidelity": "summary_only",
            "thread_fidelity": "single_event",
            "identity_fidelity": "account_owner",
            "time_fidelity": "provider_event",
            "deep_link_available": True,
            "raw_payload_available": True,
            "traceability_level": "partial",
            "limitations": [],
        },
        content={
            "normalized_text": item.raw_text,
            "raw_text_snapshot": item.raw_text,
            "language": "en-US",
            "content_format": "calendar_event",
        },
        source_identity={
            "sender_display_name": account_email,
            "sender_id": account_email,
            "recipients": [],
            "is_directed_to_user": False,
        },
        time={
            "occurred_at": item.start_at.isoformat(),
            "received_at": now_iso,
            "timezone": "local",
        },
        thread={
            "thread_id": item.external_event_id,
            "thread_title": item.title,
            "previous_messages": [],
        },
        attachments=[],
        traceability={
            "deep_link": item.deep_link,
            "source_label": f"Google Calendar / {item.calendar_id}",
            "raw_snapshot_ref": f"google_calendar/{item.external_event_id}",
            "evidence_available": True,
            "traceability_level": "partial",
        },
    )
    if existing is None:
        db.add(CanonicalInputModel(id=input_id, payload_json=payload.model_dump(mode="json")))
    else:
        existing.payload_json = payload.model_dump(mode="json")
    db.commit()
    return input_id


def _upsert_gmail_draft(
    db: Session,
    input_id: str,
    item: GmailStubMessage,
) -> tuple[WorkItemDraftModel, bool]:
    existing = _find_gmail_draft(db, item.external_message_id)
    draft_payload = WorkItemDraft(
        draft_id=existing.id if existing is not None else str(uuid4()),
        source_input_ids=[input_id],
        candidate_kind="task",
        candidate_type="gmail_follow_up",
        status="pending_review",
        item_kind=ValueWithConfidence(
            value="task",
            confidence=0.97,
            inference="connector_sync",
            evidence_ids=["gmail-task-kind"],
        ),
        title=ValueWithConfidence(
            value=item.task_title,
            confidence=0.92,
            inference="connector_sync",
            evidence_ids=["gmail-task-title"],
        ),
        project=None,
        requester=ValueWithConfidence(
            value=item.sender_name,
            confidence=0.84,
            inference="connector_sync",
            evidence_ids=["gmail-sender"],
        ),
        time={
            "start_at": None,
            "end_at": None,
            "hard_deadline": {
                "value": item.deadline_at.isoformat(),
                "confidence": 0.86,
                "inference": "connector_sync",
                "evidence_ids": ["gmail-deadline"],
            },
            "soft_deadline": None,
            "preferred_windows": [],
        },
        duration=DurationEstimate(
            estimated_min=45,
            estimated_max=45,
            splittable=False,
            min_chunk_min=45,
            confidence=0.78,
        ),
        constraints={"hard_drafts": [], "soft_drafts": []},
        dependencies=[],
        priority={
            "base_score": item.priority_score,
            "adjusted_score": item.priority_score,
            "confidence": 0.72,
            "reason_codes": ["gmail_follow_up"],
        },
        evidence=[
            {
                "evidence_id": "gmail-task-title",
                "source_input_id": input_id,
                "quote": item.raw_text,
                "deep_link": item.deep_link,
            }
        ],
        traceability={
            "source_label": f"Gmail / {item.sender_name} / {item.subject}",
            "traceability_level": "full",
            "deep_link": item.deep_link,
            "language": "en-US",
            "provider_message_id": item.external_message_id,
            "provider_thread_id": item.thread_id,
            "label": item.label,
        },
        user_edits={},
    )
    if existing is None:
        row = WorkItemDraftModel(
            id=draft_payload.draft_id,
            status=draft_payload.status,
            candidate_kind=draft_payload.candidate_kind,
            title=str(draft_payload.title.value),
            payload_json=draft_payload.model_dump(mode="json"),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row, True

    existing.status = "pending_review"
    existing.candidate_kind = draft_payload.candidate_kind
    existing.title = str(draft_payload.title.value)
    existing.payload_json = draft_payload.model_dump(mode="json")
    db.commit()
    db.refresh(existing)
    return existing, False


def _upsert_google_calendar_work_item(
    db: Session,
    connector_instance_id: str,
    account_email: str,
    input_id: str,
    item: GoogleCalendarStubItem,
    locked_default: bool,
) -> tuple[ConfirmedWorkItemModel, bool]:
    existing = _find_google_calendar_work_item(db, item.external_event_id)
    now_iso = datetime.utcnow().isoformat()
    duration_minutes = int((item.end_at - item.start_at).total_seconds() // 60)
    provenance_json = {
        "source": "google_calendar_sync",
        "connector_instance_id": connector_instance_id,
        "source_input_ids": [input_id],
        "provider_event_id": item.external_event_id,
        "calendar_id": item.calendar_id,
        "imported_at": now_iso,
    }
    traceability_json = {
        "deep_link": item.deep_link,
        "source_label": f"Google Calendar / {item.calendar_id}",
        "raw_snapshot_ref": f"google_calendar/{item.external_event_id}",
        "evidence_available": True,
        "traceability_level": "partial",
        "provider_event_id": item.external_event_id,
    }
    payload_json = {
        "origin": "google_calendar_import",
        "external_calendar": {
            "provider": "google_calendar",
            "calendar_id": item.calendar_id,
            "external_event_id": item.external_event_id,
            "provider_revision": item.provider_revision,
            "account_email": account_email,
            "deep_link": item.deep_link,
        },
        "raw_text_snapshot": item.raw_text,
    }
    if existing is None:
        row = ConfirmedWorkItemModel(
            id=str(uuid4()),
            kind="event",
            status="ready",
            title=item.title,
            description=item.raw_text,
            project=None,
            priority_score=45,
            deadline_at=None,
            start_at=item.start_at,
            end_at=item.end_at,
            estimated_duration_min=duration_minutes,
            locked=locked_default,
            provenance_json=provenance_json,
            traceability_json=traceability_json,
            payload_json=payload_json,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row, True

    existing.kind = "event"
    existing.status = "ready"
    existing.title = item.title
    existing.description = item.raw_text
    existing.priority_score = 45
    existing.deadline_at = None
    existing.start_at = item.start_at
    existing.end_at = item.end_at
    existing.estimated_duration_min = duration_minutes
    existing.locked = locked_default
    existing.provenance_json = provenance_json
    existing.traceability_json = traceability_json
    existing.payload_json = payload_json
    db.commit()
    db.refresh(existing)
    return existing, False


def _upsert_google_calendar_draft(
    db: Session,
    input_id: str,
    item: GoogleCalendarStubItem,
) -> tuple[WorkItemDraftModel, bool]:
    existing = _find_google_calendar_draft(db, item.external_event_id)
    duration_minutes = int((item.end_at - item.start_at).total_seconds() // 60)
    draft_payload = WorkItemDraft(
        draft_id=existing.id if existing is not None else str(uuid4()),
        source_input_ids=[input_id],
        candidate_kind="event",
        candidate_type="calendar_import",
        status="pending_review",
        item_kind=ValueWithConfidence(
            value="event",
            confidence=0.98,
            inference="connector_sync",
            evidence_ids=["calendar-event-kind"],
        ),
        title=ValueWithConfidence(
            value=item.title,
            confidence=0.95,
            inference="connector_sync",
            evidence_ids=["calendar-event-title"],
        ),
        project=None,
        requester=ValueWithConfidence(
            value=f"Google Calendar / {item.calendar_id}",
            confidence=0.75,
            inference="connector_sync",
            evidence_ids=["calendar-event-source"],
        ),
        time={
            "start_at": item.start_at.isoformat(),
            "end_at": item.end_at.isoformat(),
            "hard_deadline": None,
            "soft_deadline": None,
            "preferred_windows": [],
        },
        duration=DurationEstimate(
            estimated_min=duration_minutes,
            estimated_max=duration_minutes,
            splittable=False,
            min_chunk_min=duration_minutes,
            confidence=0.95,
        ),
        constraints={"hard_drafts": [], "soft_drafts": []},
        dependencies=[],
        priority={
            "base_score": 40,
            "adjusted_score": 40,
            "confidence": 0.6,
            "reason_codes": ["calendar_import"],
        },
        evidence=[
            {
                "evidence_id": "calendar-event-title",
                "source_input_id": input_id,
                "quote": item.raw_text,
                "deep_link": item.deep_link,
            }
        ],
        traceability={
            "source_label": f"Google Calendar / {item.calendar_id}",
            "traceability_level": "partial",
            "deep_link": item.deep_link,
            "language": "en-US",
            "provider_event_id": item.external_event_id,
            "calendar_id": item.calendar_id,
        },
        user_edits={},
    )
    if existing is None:
        row = WorkItemDraftModel(
            id=draft_payload.draft_id,
            status=draft_payload.status,
            candidate_kind=draft_payload.candidate_kind,
            title=str(draft_payload.title.value),
            payload_json=draft_payload.model_dump(mode="json"),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row, True

    existing.status = "pending_review"
    existing.candidate_kind = draft_payload.candidate_kind
    existing.title = str(draft_payload.title.value)
    existing.payload_json = draft_payload.model_dump(mode="json")
    db.commit()
    db.refresh(existing)
    return existing, False


def _mark_google_calendar_draft_confirmed(db: Session, external_event_id: str) -> None:
    row = _find_google_calendar_draft(db, external_event_id)
    if row is None or row.status != "pending_review":
        return
    payload = dict(row.payload_json)
    payload["status"] = "confirmed"
    row.status = "confirmed"
    row.payload_json = payload
    db.commit()


def _find_gmail_input(db: Session, external_message_id: str) -> CanonicalInputModel | None:
    for row in db.query(CanonicalInputModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
        if (
            source.get("connector_id") == GMAIL_CONNECTOR_ID
            and source.get("provider_event_id") == external_message_id
        ):
            return row
    return None


def _find_google_calendar_input(db: Session, external_event_id: str) -> CanonicalInputModel | None:
    for row in db.query(CanonicalInputModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
        if (
            source.get("connector_id") == GOOGLE_CALENDAR_CONNECTOR_ID
            and source.get("provider_event_id") == external_event_id
        ):
            return row
    return None


def _find_google_calendar_work_item(
    db: Session, external_event_id: str
) -> ConfirmedWorkItemModel | None:
    for row in db.query(ConfirmedWorkItemModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        external_calendar = (
            payload.get("external_calendar")
            if isinstance(payload.get("external_calendar"), dict)
            else {}
        )
        if external_calendar.get("external_event_id") == external_event_id:
            return row
    return None


def _find_gmail_draft(db: Session, external_message_id: str) -> WorkItemDraftModel | None:
    for row in db.query(WorkItemDraftModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        traceability = (
            payload.get("traceability") if isinstance(payload.get("traceability"), dict) else {}
        )
        if traceability.get("provider_message_id") == external_message_id:
            return row
    return None


def _find_google_calendar_draft(db: Session, external_event_id: str) -> WorkItemDraftModel | None:
    for row in db.query(WorkItemDraftModel).all():
        payload = row.payload_json if isinstance(row.payload_json, dict) else {}
        traceability = (
            payload.get("traceability") if isinstance(payload.get("traceability"), dict) else {}
        )
        if traceability.get("provider_event_id") == external_event_id:
            return row
    return None


def _format_calendar_label(calendar_id: str) -> str:
    label = calendar_id.replace("_", " ").replace("-", " ").strip()
    return label.title() or "Primary"


def get_setting_value_or_default(db: Session, key: str, fallback: object) -> object:
    row = db.get(SettingModel, key)
    if row is None:
        return fallback
    return row.value_json


def _get_default_instance(db: Session, connector_id: str) -> ConnectorInstanceModel:
    instance_id = CONNECTOR_INSTANCE_IDS.get(connector_id)
    if not instance_id:
        raise TaskOSError(
            f"Connector does not support connect/disconnect: {connector_id}",
            400,
            "unsupported_connector_auth",
        )
    row = db.get(ConnectorInstanceModel, instance_id)
    if row is None:
        raise TaskOSError(
            f"Unknown connector instance: {instance_id}", 404, "unknown_connector_instance"
        )
    return row


def _get_source_prefix(instance_id: str) -> str:
    prefix = CONNECTOR_SOURCE_PREFIXES.get(instance_id)
    if not prefix:
        raise TaskOSError(
            f"Unsupported connector source: {instance_id}", 400, "unsupported_connector_source"
        )
    return prefix


def _upsert_setting(db: Session, key: str, value: object) -> None:
    row = db.get(SettingModel, key)
    if row is None:
        db.add(SettingModel(key=key, value_json=value, updated_at=datetime.utcnow()))
    else:
        row.value_json = value
        row.updated_at = datetime.utcnow()


def _serialize_instance(row: ConnectorInstanceModel) -> ConnectorInstance:
    return ConnectorInstance(
        id=row.id,
        connector_id=row.connector_id,
        account_label=row.account_label,
        enabled=row.enabled,
        polling_interval_min=row.polling_interval_min,
        last_sync_at=row.last_sync_at,
        last_error=row.last_error,
    )
