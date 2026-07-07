type Translate = (key: string) => string;

const DRAFT_KIND_KEYS: Record<string, string> = {
  task: "workItem.typeTask",
  event: "workItem.typeEvent",
  unknown: "workItem.typeUnknown",
};

const DRAFT_STATUS_KEYS: Record<string, string> = {
  pending_review: "inbox.statusPendingReview",
  confirmed: "inbox.statusConfirmed",
  ignored: "inbox.statusIgnored",
};

const WORK_ITEM_STATUS_KEYS: Record<string, string> = {
  backlog: "workItem.statusBacklog",
  ready: "workItem.statusReady",
  scheduled: "workItem.statusScheduled",
  in_progress: "workItem.statusInProgress",
  completed: "workItem.statusCompleted",
  cancelled: "workItem.statusCancelled",
};

const RULE_KIND_KEYS: Record<string, string> = {
  energy_window: "ruleKinds.energyWindow",
  project_priority_delta: "ruleKinds.projectPriorityDelta",
  unavailable_window: "ruleKinds.unavailableWindow",
  general_preference: "ruleKinds.generalPreference",
};

const LOG_SEVERITY_KEYS: Record<string, string> = {
  debug: "logs.levelDebug",
  info: "logs.levelInfo",
  warning: "logs.levelWarning",
  error: "logs.levelError",
};

const LOG_STAGE_KEYS: Record<string, string> = {
  canonical_input_created: "logs.stageCanonicalInputCreated",
  analyze: "logs.stageAnalyze",
  analyze_failed: "logs.stageAnalyzeFailed",
  draft_created: "logs.stageDraftCreated",
  draft_confirmed: "logs.stageDraftConfirmed",
  draft_ignored: "logs.stageDraftIgnored",
  work_item_created: "logs.stageWorkItemCreated",
  schedule_options_unavailable: "logs.stageScheduleOptionsUnavailable",
  schedule_created: "logs.stageScheduleCreated",
  schedule_removed: "logs.stageScheduleRemoved",
  calendar_publish_succeeded: "logs.stageCalendarPublishSucceeded",
  calendar_publish_removed: "logs.stageCalendarPublishRemoved",
  preference_chat: "logs.stagePreferenceChat",
  connector_auth_started: "logs.stageConnectorAuthStarted",
  connector_auth_connected: "logs.stageConnectorAuthConnected",
  connector_auth_disconnected: "logs.stageConnectorAuthDisconnected",
  connector_polling_started: "logs.stageConnectorPollingStarted",
  connector_polling_completed: "logs.stageConnectorPollingCompleted",
  connector_polling_failed: "logs.stageConnectorPollingFailed",
  gmail_input_upserted: "logs.stageGmailInputUpserted",
  gmail_draft_upserted: "logs.stageGmailDraftUpserted",
  calendar_import_upserted: "logs.stageCalendarImportUpserted",
  calendar_draft_upserted: "logs.stageCalendarDraftUpserted",
  dev_test: "logs.stageDevTest",
};

const CONNECTOR_DISPLAY_KEYS: Record<string, string> = {
  manual: "controlCenter.connectorManualSource",
  gmail: "controlCenter.connectorGmail",
  google_calendar: "controlCenter.connectorGoogleCalendar",
};

const CONNECTOR_ACCOUNT_LABEL_KEYS: Record<string, string> = {
  "Manual Source": "controlCenter.accountManualSource",
  "Personal Gmail": "controlCenter.accountPersonalGmail",
  "Primary Calendar": "controlCenter.accountPrimaryCalendar",
};

export const KNOWN_LOG_STAGES = Object.keys(LOG_STAGE_KEYS);

export function formatDraftKindLabel(t: Translate, kind: string): string {
  return translateFromMap(t, DRAFT_KIND_KEYS, kind);
}

export function formatDraftStatusLabel(t: Translate, status: string): string {
  return translateFromMap(t, DRAFT_STATUS_KEYS, status);
}

export function formatWorkItemStatusLabel(t: Translate, status: string): string {
  return translateFromMap(t, WORK_ITEM_STATUS_KEYS, status);
}

export function formatRuleKindLabel(t: Translate, kind: string): string {
  return translateFromMap(t, RULE_KIND_KEYS, kind);
}

export function formatLogSeverityLabel(t: Translate, severity: string): string {
  return translateFromMap(t, LOG_SEVERITY_KEYS, severity);
}

export function formatLogStageLabel(t: Translate, stage: string): string {
  return translateFromMap(t, LOG_STAGE_KEYS, stage);
}

export function formatConnectorDisplayName(t: Translate, connectorId: string, fallback: string): string {
  const key = CONNECTOR_DISPLAY_KEYS[connectorId];
  return key ? t(key) : fallback;
}

export function formatConnectorAccountLabel(t: Translate, fallback: string): string {
  const key = CONNECTOR_ACCOUNT_LABEL_KEYS[fallback];
  return key ? t(key) : fallback;
}

function translateFromMap(t: Translate, mapping: Record<string, string>, value: string): string {
  const key = mapping[value];
  if (key) {
    return t(key);
  }
  return humanizeCode(value);
}

function humanizeCode(value: string): string {
  return value
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
