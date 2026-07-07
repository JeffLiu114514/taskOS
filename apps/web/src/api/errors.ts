import { APIError } from "./client";

type Translate = (key: string) => string;

const ERROR_KEY_BY_CODE: Record<string, string> = {
  schedule_duration_exceeds_working_hours: "errors.scheduleDurationExceedsWorkingHours",
  schedule_deadline_passed: "errors.scheduleDeadlinePassed",
  schedule_no_slot_before_deadline: "errors.scheduleNoSlotBeforeDeadline",
  schedule_all_slots_conflicted: "errors.scheduleAllSlotsConflicted",
  schedule_no_free_slot_next_seven_days: "errors.scheduleNoFreeSlotNextSevenDays",
  google_calendar_not_connected: "errors.googleCalendarNotConnected",
  invalid_polling_interval: "errors.invalidPollingInterval",
  no_draft_generated: "errors.noDraftGenerated",
  unknown_setting: "errors.unknownSetting",
  backup_not_found: "errors.backupNotFound",
  invalid_backup_id: "errors.invalidBackupId",
  unknown_connector_instance: "errors.unknownConnectorInstance",
  ollama_unavailable: "errors.ollamaUnavailablePrefix",
  google_calendar_publish_failed: "errors.googleCalendarPublishFailed",
  google_calendar_unpublish_failed: "errors.googleCalendarUnpublishFailed",
};

const EXACT_MESSAGE_KEY: Record<string, string> = {
  "OAuth connection not configured yet.": "errors.connectorOauthNotConfigured",
  "Connector is disabled. Enable it before running sync-now.":
    "errors.connectorDisabled",
  "No Gmail labels are selected for sync.": "errors.noGmailLabelsSelected",
  "No Google Calendar sources are selected for import.":
    "errors.noGoogleCalendarSourcesSelected",
};

function localizeMessageText(message: string, t: Translate): string {
  const directKey = EXACT_MESSAGE_KEY[message];
  if (directKey) {
    return t(directKey);
  }

  const ollamaPrefix = "Unable to reach Ollama at ";
  if (message.startsWith(ollamaPrefix)) {
    return `${t("errors.ollamaUnavailablePrefix")} ${message.slice(ollamaPrefix.length)}`;
  }

  return message || t("errors.genericRequestFailed");
}

export function getApiErrorMessage(error: unknown, t: Translate): string {
  if (error instanceof APIError && error.code) {
    if (error.code === "ollama_unavailable") {
      return error.message ? localizeMessageText(error.message, t) : t("controlCenter.ollamaUnavailable");
    }

    const translationKey = ERROR_KEY_BY_CODE[error.code];
    if (translationKey) {
      return t(translationKey);
    }
  }
  if (typeof error === "string") {
    return localizeMessageText(error, t);
  }
  if (error instanceof Error && error.message) {
    return localizeMessageText(error.message, t);
  }
  return t("errors.genericRequestFailed");
}
