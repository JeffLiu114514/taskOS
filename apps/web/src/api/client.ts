import type {
  CanonicalInput,
  ConfirmedWorkItem,
  LogEvent,
  ScheduleBlock,
  Setting,
  WorkItemDraft,
} from "@taskos/shared-schemas";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export class APIError extends Error {
  code?: string;
  status: number;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "APIError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new APIError(
      data?.error?.message ?? `Request failed: ${response.status}`,
      response.status,
      data?.error?.code,
    );
  }
  return response.json() as Promise<T>;
}

function buildLogQuery(filters: LogFilters = {}): string {
  const params = new URLSearchParams();
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.stage) params.set("stage", filters.stage);
  if (filters.connectorId) params.set("connector_id", filters.connectorId);
  if (filters.relatedId) params.set("related_id", filters.relatedId);
  if (filters.since) params.set("since", filters.since);
  if (filters.until) params.set("until", filters.until);
  return params.size ? `?${params.toString()}` : "";
}

export type ManualEntry = {
  id: string;
  title: Record<string, string>;
  summary: Record<string, string>;
  aliases: string[];
  user_intents: string[];
  settings_paths: string[];
  steps: string[];
  caveats: string[];
  related_entries: string[];
};

export type HelpTooltipEntry = {
  key: string;
  title: Record<"zh-CN" | "en-US", string>;
  body: Record<"zh-CN" | "en-US", string>;
  related_manual_entry?: string | null;
};

export type RuleDraft = {
  id: string;
  status: string;
  title: string;
  rule_kind: string;
  payload: Record<string, unknown>;
};

export type ScheduleOption = {
  option_id: string;
  start_at: string;
  end_at: string;
  reason_codes: string[];
};

export type ConnectorManifest = {
  connector_id: string;
  display_name: string;
  category: string;
  auth_methods: string[];
  capture_modes: string[];
  supports_deep_link: boolean;
  supports_thread_context: boolean;
  supports_sender_identity: boolean;
  supports_attachments: boolean;
  supports_polling: boolean;
  supports_webhook_optional: boolean;
  outputs: string[];
  status: string;
};

export type ConnectorStatus = {
  connector_id: string;
  display_name: string;
  status: string;
  last_sync_at: string | null;
  last_error: string | null;
};

export type ConnectorInstance = {
  id: string;
  connector_id: string;
  account_label: string;
  enabled: boolean;
  polling_interval_min: number | null;
  last_sync_at: string | null;
  last_error: string | null;
};

export type ConnectorSyncResult = {
  instance: ConnectorInstance;
  outcome: "noop" | "success" | "error";
  message: string;
};

export type ConnectorConnectionResult = {
  instance: ConnectorInstance;
  auth_state: "disconnected" | "stub_connected" | "oauth_connected";
  account_email: string | null;
  message: string;
};

export type GmailOAuthStartRequest = {
  client_id: string;
  client_secret?: string | null;
  login_hint?: string | null;
};

export type GmailOAuthStartResponse = {
  auth_session_id: string;
  authorize_url: string;
  redirect_uri: string;
  expires_at: string;
};

export type GmailOAuthSessionStatus = {
  auth_session_id: string;
  status: "pending_user" | "connected" | "error";
  authorize_url: string;
  redirect_uri: string;
  expires_at: string;
  account_email: string | null;
  error_message: string | null;
};

export type GoogleCalendarOAuthStartRequest = {
  client_id: string;
  client_secret?: string | null;
  login_hint?: string | null;
};

export type GoogleCalendarOAuthStartResponse = {
  auth_session_id: string;
  authorize_url: string;
  redirect_uri: string;
  expires_at: string;
};

export type GoogleCalendarOAuthSessionStatus = {
  auth_session_id: string;
  status: "pending_user" | "connected" | "error";
  authorize_url: string;
  redirect_uri: string;
  expires_at: string;
  account_email: string | null;
  error_message: string | null;
};

export type ModelStageStatus = {
  stage: string;
  model_name: string;
  source: "preset" | "manual";
};

export type OllamaStatus = {
  base_url: string;
  healthy: boolean;
  checked_at: string;
  available_models: string[];
  error: string | null;
};

export type ModelsStatus = {
  active_preset: string;
  provider_backend: "mock" | "ollama";
  stages: ModelStageStatus[];
  ollama: OllamaStatus;
};

export type LogFilters = {
  severity?: string;
  stage?: string;
  connectorId?: string;
  relatedId?: string;
  since?: string;
  until?: string;
};

export type DebugBundleExport = {
  exported_at: string;
  filters: Record<string, unknown>;
  logs: LogEvent[];
  connector_status: ConnectorStatus[];
};

export type SettingsMeta = {
  environment: string;
  vault_path: string;
  db_path: string;
};

export type DataSnapshotCounts = {
  settings: number;
  connector_instances: number;
  canonical_inputs: number;
  work_item_drafts: number;
  confirmed_work_items: number;
  schedule_blocks: number;
  preference_messages: number;
  rule_drafts: number;
  active_rules: number;
  log_events: number;
};

export type DataExportBundle = {
  exported_at: string;
  app_version: string;
  counts: DataSnapshotCounts;
  settings: Setting[];
  connector_instances: ConnectorInstance[];
  canonical_inputs: CanonicalInput[];
  work_item_drafts: WorkItemDraft[];
  confirmed_work_items: ConfirmedWorkItem[];
  schedule_blocks: ScheduleBlock[];
  preference_messages: Array<{ id: string; role: string; text: string; created_at: string }>;
  rule_drafts: RuleDraft[];
  active_rules: Array<{
    id: string;
    title: string;
    rule_kind: string;
    payload: Record<string, unknown>;
    created_at: string;
  }>;
  log_events: LogEvent[];
};

export type DataImportResult = {
  imported_at: string;
  counts: DataSnapshotCounts;
};

export type LocalBackupRecord = {
  backup_id: string;
  file_name: string;
  file_path: string;
  exported_at: string;
  size_bytes: number;
  counts: DataSnapshotCounts;
};

export type LocalBackupRestoreResult = {
  backup: LocalBackupRecord;
  import_result: DataImportResult;
};

export const api = {
  getSettings: () => request<Setting[]>("/settings"),
  getHelpTooltips: () => request<HelpTooltipEntry[]>("/help/tooltips"),
  getSettingsMeta: () => request<SettingsMeta>("/settings/meta"),
  exportDataBundle: () => request<DataExportBundle>("/data/export"),
  importDataBundle: (payload: DataExportBundle) =>
    request<DataImportResult>("/data/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listLocalBackups: () => request<LocalBackupRecord[]>("/data/backups"),
  createLocalBackup: () =>
    request<LocalBackupRecord>("/data/backups", {
      method: "POST",
    }),
  restoreLocalBackup: (backupId: string) =>
    request<LocalBackupRestoreResult>(`/data/backups/${encodeURIComponent(backupId)}/restore`, {
      method: "POST",
    }),
  patchSetting: (key: string, value_json: unknown) =>
    request<Setting>(`/settings/${key}`, {
      method: "PATCH",
      body: JSON.stringify({ value_json }),
    }),
  getLogs: (filters: LogFilters = {}) => request<LogEvent[]>(`/logs${buildLogQuery(filters)}`),
  exportDebugBundle: (filters: LogFilters = {}) =>
    request<DebugBundleExport>(`/logs/export${buildLogQuery(filters)}`),
  createManualInput: (payload: {
    raw_text: string;
    source_label?: string | null;
    occurred_at?: string | null;
    language?: string | null;
  }) =>
    request<{ input_id: string } & Record<string, unknown>>("/inputs/manual", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  analyzeInput: (inputId: string) =>
    request<WorkItemDraft>(`/inputs/${inputId}/analyze`, {
      method: "POST",
    }),
  getInput: (inputId: string) => request<CanonicalInput>(`/inputs/${inputId}`),
  getDrafts: (status = "pending_review") =>
    request<WorkItemDraft[]>(`/drafts?status=${encodeURIComponent(status)}`),
  getDraft: (draftId: string) => request<WorkItemDraft>(`/drafts/${draftId}`),
  patchDraft: (draftId: string, payload: Record<string, unknown>) =>
    request<WorkItemDraft>(`/drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  confirmDraft: (draftId: string, payload: Record<string, unknown>) =>
    request<ConfirmedWorkItem>(`/drafts/${draftId}/confirm`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  ignoreDraft: (draftId: string) =>
    request<{ status: string }>(`/drafts/${draftId}/ignore`, {
      method: "POST",
    }),
  getWorkItems: () => request<ConfirmedWorkItem[]>("/work-items"),
  getWorkItem: (workItemId: string) => request<ConfirmedWorkItem>(`/work-items/${workItemId}`),
  createWorkItem: (payload: Record<string, unknown>) =>
    request<ConfirmedWorkItem>("/work-items", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getScheduleBlocks: () => request<ScheduleBlock[]>("/schedule-blocks"),
  getScheduleOptions: (workItemId: string) =>
    request<ScheduleOption[]>(`/work-items/${workItemId}/schedule-options`, {
      method: "POST",
    }),
  scheduleTask: (workItemId: string, payload: ScheduleOption) =>
    request<ScheduleBlock>(`/work-items/${workItemId}/schedule`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  publishScheduleBlock: (blockId: string) =>
    request<ScheduleBlock>(`/schedule-blocks/${blockId}/publish`, {
      method: "POST",
    }),
  unpublishScheduleBlock: (blockId: string) =>
    request<ScheduleBlock>(`/schedule-blocks/${blockId}/unpublish`, {
      method: "POST",
    }),
  unschedule: (blockId: string) =>
    request<{ status: string }>(`/schedule-blocks/${blockId}/unschedule`, {
      method: "POST",
    }),
  getConnectorManifests: () => request<ConnectorManifest[]>("/connectors/manifests"),
  getConnectorStatus: () => request<ConnectorStatus[]>("/connectors/status"),
  getConnectorInstances: () => request<ConnectorInstance[]>("/connectors/instances"),
  patchConnectorInstance: (instanceId: string, payload: { enabled?: boolean; polling_interval_min?: number }) =>
    request<ConnectorInstance>(`/connectors/instances/${instanceId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  syncConnectorInstance: (instanceId: string) =>
    request<ConnectorSyncResult>(`/connectors/instances/${instanceId}/sync-now`, {
      method: "POST",
    }),
  connectGmail: (account_email?: string) =>
    request<ConnectorConnectionResult>("/connectors/gmail/connect", {
      method: "POST",
      body: JSON.stringify({ account_email }),
    }),
  startGmailOAuth: (payload: GmailOAuthStartRequest) =>
    request<GmailOAuthStartResponse>("/connectors/gmail/oauth/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getGmailOAuthSession: (sessionId: string) =>
    request<GmailOAuthSessionStatus>(
      `/connectors/gmail/oauth/sessions/${encodeURIComponent(sessionId)}`,
    ),
  disconnectGmail: () =>
    request<ConnectorConnectionResult>("/connectors/gmail/disconnect", {
      method: "POST",
    }),
  startGoogleCalendarOAuth: (payload: GoogleCalendarOAuthStartRequest) =>
    request<GoogleCalendarOAuthStartResponse>("/connectors/google-calendar/oauth/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getGoogleCalendarOAuthSession: (sessionId: string) =>
    request<GoogleCalendarOAuthSessionStatus>(
      `/connectors/google-calendar/oauth/sessions/${encodeURIComponent(sessionId)}`,
    ),
  connectGoogleCalendar: (account_email?: string) =>
    request<ConnectorConnectionResult>("/connectors/google-calendar/connect", {
      method: "POST",
      body: JSON.stringify({ account_email }),
    }),
  disconnectGoogleCalendar: () =>
    request<ConnectorConnectionResult>("/connectors/google-calendar/disconnect", {
      method: "POST",
    }),
  getModelStatus: () => request<ModelsStatus>("/models/status"),
  sendPreferenceMessage: (text: string) =>
    request<RuleDraft>("/preference-chat/messages", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  getRuleDrafts: () => request<RuleDraft[]>("/rules/drafts"),
  getActiveRules: () => request<RuleDraft[]>("/rules"),
  confirmRule: (ruleId: string) =>
    request<RuleDraft>(`/rules/${ruleId}/confirm`, {
      method: "POST",
    }),
  getManualIndex: () => request<ManualEntry[]>("/manual/index"),
  searchManual: (query: string) => request<ManualEntry[]>(`/manual/search?q=${encodeURIComponent(query)}`),
};
