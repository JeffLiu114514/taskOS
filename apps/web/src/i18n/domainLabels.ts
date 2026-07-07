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
