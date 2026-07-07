from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ValueWithConfidence(BaseModel):
    value: Any = None
    confidence: float = 0.5
    inference: str = "derived"
    evidence_ids: list[str] = Field(default_factory=list)


class DurationEstimate(BaseModel):
    estimated_min: int = 60
    estimated_max: int = 60
    splittable: bool = False
    min_chunk_min: int = 60
    confidence: float = 0.5


class EvidenceSnippet(BaseModel):
    evidence_id: str
    source_input_id: str
    quote: str
    deep_link: str | None = None


class CanonicalInputCreate(BaseModel):
    raw_text: str
    source_label: str | None = None
    occurred_at: datetime | None = None
    language: str | None = None


class CanonicalInput(BaseModel):
    schema_version: str = "0.3"
    input_id: str
    source: dict[str, Any]
    visibility: dict[str, Any]
    content: dict[str, Any]
    source_identity: dict[str, Any]
    time: dict[str, Any]
    thread: dict[str, Any]
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    traceability: dict[str, Any]


class WorkItemDraft(BaseModel):
    draft_id: str
    source_input_ids: list[str]
    candidate_kind: Literal["task", "event", "unknown"] = "unknown"
    candidate_type: str = "new_item"
    status: Literal["pending_review", "confirmed", "ignored"] = "pending_review"
    item_kind: ValueWithConfidence
    title: ValueWithConfidence
    project: ValueWithConfidence | None = None
    requester: ValueWithConfidence | None = None
    time: dict[str, Any]
    duration: DurationEstimate
    constraints: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[dict[str, Any]] = Field(default_factory=list)
    priority: dict[str, Any] = Field(default_factory=dict)
    evidence: list[EvidenceSnippet] = Field(default_factory=list)
    traceability: dict[str, Any]
    user_edits: dict[str, Any] = Field(default_factory=dict)


class DraftUpdateRequest(BaseModel):
    candidate_kind: Literal["task", "event", "unknown"] | None = None
    title: str | None = None
    deadline_at: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    estimated_duration_min: int | None = None
    priority_score: int | None = None


class DraftConfirmRequest(BaseModel):
    kind: Literal["task", "event"] | None = None
    title: str | None = None
    deadline_at: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    estimated_duration_min: int | None = None
    priority_score: int | None = None


class ConfirmedWorkItemCreate(BaseModel):
    kind: Literal["task", "event"]
    title: str
    description: str | None = None
    project: str | None = None
    priority_score: int = 50
    deadline_at: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    estimated_duration_min: int | None = None


class ConfirmedWorkItem(BaseModel):
    id: str
    kind: Literal["task", "event"]
    status: Literal["backlog", "ready", "scheduled", "in_progress", "completed", "cancelled"]
    title: str
    description: str | None = None
    project: str | None = None
    priority_score: int
    deadline_at: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    estimated_duration_min: int | None = None
    provenance: dict[str, Any]
    traceability: dict[str, Any]
    locked: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)


class ScheduleOption(BaseModel):
    option_id: str
    start_at: datetime
    end_at: datetime
    reason_codes: list[str]


class ScheduleRequest(BaseModel):
    option_id: str
    start_at: datetime
    end_at: datetime
    reason_codes: list[str]


class ScheduleBlock(BaseModel):
    id: str
    work_item_id: str
    title: str
    start_at: datetime
    end_at: datetime
    status: str
    reason_codes: list[str]
    payload: dict[str, Any] = Field(default_factory=dict)


class SettingRecord(BaseModel):
    key: str
    value_json: Any
    updated_at: datetime


class SettingUpdateRequest(BaseModel):
    value_json: Any



class SettingsMeta(BaseModel):
    environment: str
    vault_path: str
    db_path: str


class LogEvent(BaseModel):
    id: str
    timestamp: datetime
    severity: Literal["debug", "info", "warning", "error"]
    stage: str
    message: str
    related_ids: dict[str, str | None] = Field(default_factory=dict)
    details_json: dict[str, Any] = Field(default_factory=dict)



class DebugBundleExport(BaseModel):
    exported_at: datetime
    filters: dict[str, Any] = Field(default_factory=dict)
    logs: list[LogEvent] = Field(default_factory=list)
    connector_status: list["ConnectorStatus"] = Field(default_factory=list)


class PreferenceMessageRecord(BaseModel):
    id: str
    role: str
    text: str
    created_at: datetime


class ActiveRuleRecord(BaseModel):
    id: str
    title: str
    rule_kind: str
    payload: dict[str, Any]
    created_at: datetime


class DataSnapshotCounts(BaseModel):
    settings: int = 0
    connector_instances: int = 0
    canonical_inputs: int = 0
    work_item_drafts: int = 0
    confirmed_work_items: int = 0
    schedule_blocks: int = 0
    preference_messages: int = 0
    rule_drafts: int = 0
    active_rules: int = 0
    log_events: int = 0


class DataExportBundle(BaseModel):
    exported_at: datetime
    app_version: str
    counts: DataSnapshotCounts
    settings: list[SettingRecord] = Field(default_factory=list)
    connector_instances: list["ConnectorInstance"] = Field(default_factory=list)
    canonical_inputs: list[CanonicalInput] = Field(default_factory=list)
    work_item_drafts: list[WorkItemDraft] = Field(default_factory=list)
    confirmed_work_items: list[ConfirmedWorkItem] = Field(default_factory=list)
    schedule_blocks: list[ScheduleBlock] = Field(default_factory=list)
    preference_messages: list[PreferenceMessageRecord] = Field(default_factory=list)
    rule_drafts: list[RuleDraft] = Field(default_factory=list)
    active_rules: list[ActiveRuleRecord] = Field(default_factory=list)
    log_events: list[LogEvent] = Field(default_factory=list)


class DataImportResult(BaseModel):
    imported_at: datetime
    counts: DataSnapshotCounts


class LocalBackupRecord(BaseModel):
    backup_id: str
    file_name: str
    file_path: str
    exported_at: datetime
    size_bytes: int
    counts: DataSnapshotCounts


class LocalBackupRestoreResult(BaseModel):
    backup: LocalBackupRecord
    import_result: DataImportResult


class PreferenceMessageCreate(BaseModel):
    text: str


class RuleDraft(BaseModel):
    id: str
    status: str
    title: str
    rule_kind: str
    payload: dict[str, Any]


class ManualBookEntry(BaseModel):
    id: str
    title: dict[str, str]
    summary: dict[str, str]
    aliases: list[str]
    user_intents: list[str]
    settings_paths: list[str]
    steps: list[str]
    caveats: list[str]
    related_entries: list[str]


class HelpTooltipEntry(BaseModel):
    key: str
    title: dict[str, str]
    body: dict[str, str]
    related_manual_entry: str | None = None


class ConnectorManifest(BaseModel):
    connector_id: str
    display_name: str
    category: str
    auth_methods: list[str]
    capture_modes: list[str]
    supports_deep_link: bool
    supports_thread_context: bool
    supports_sender_identity: bool
    supports_attachments: bool
    supports_polling: bool
    supports_webhook_optional: bool
    outputs: list[str]
    status: str


class ConnectorStatus(BaseModel):
    connector_id: str
    display_name: str
    status: str
    last_sync_at: datetime | None = None
    last_error: str | None = None


class ConnectorInstance(BaseModel):
    id: str
    connector_id: str
    account_label: str
    enabled: bool
    polling_interval_min: int | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None


class ConnectorInstanceUpdateRequest(BaseModel):
    enabled: bool | None = None
    polling_interval_min: int | None = None


class ConnectorConnectionRequest(BaseModel):
    account_email: str | None = None


class ConnectorSyncResult(BaseModel):
    instance: ConnectorInstance
    outcome: Literal["noop", "success", "error"]
    message: str


class ConnectorConnectionResult(BaseModel):
    instance: ConnectorInstance
    auth_state: Literal["disconnected", "stub_connected", "oauth_connected"]
    account_email: str | None = None
    message: str


class GmailOAuthStartRequest(BaseModel):
    client_id: str
    client_secret: str | None = None
    login_hint: str | None = None


class GmailOAuthStartResponse(BaseModel):
    auth_session_id: str
    authorize_url: str
    redirect_uri: str
    expires_at: datetime


class GmailOAuthFinishRequest(BaseModel):
    code: str


class GmailOAuthSessionStatus(BaseModel):
    auth_session_id: str
    status: Literal["pending_user", "connected", "error"]
    authorize_url: str
    redirect_uri: str
    expires_at: datetime
    account_email: str | None = None
    error_message: str | None = None


class GoogleCalendarOAuthStartRequest(BaseModel):
    client_id: str
    client_secret: str | None = None
    login_hint: str | None = None


class GoogleCalendarOAuthStartResponse(BaseModel):
    auth_session_id: str
    authorize_url: str
    redirect_uri: str
    expires_at: datetime


class GoogleCalendarOAuthFinishRequest(BaseModel):
    code: str


class GoogleCalendarOAuthSessionStatus(BaseModel):
    auth_session_id: str
    status: Literal["pending_user", "connected", "error"]
    authorize_url: str
    redirect_uri: str
    expires_at: datetime
    account_email: str | None = None
    error_message: str | None = None
