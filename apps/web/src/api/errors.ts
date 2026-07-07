import { APIError } from "./client";

type Translate = (key: string) => string;

const ERROR_KEY_BY_CODE: Record<string, string> = {
  schedule_duration_exceeds_working_hours: "errors.scheduleDurationExceedsWorkingHours",
  schedule_deadline_passed: "errors.scheduleDeadlinePassed",
  schedule_no_slot_before_deadline: "errors.scheduleNoSlotBeforeDeadline",
  schedule_all_slots_conflicted: "errors.scheduleAllSlotsConflicted",
  schedule_no_free_slot_next_seven_days: "errors.scheduleNoFreeSlotNextSevenDays",
};

export function getApiErrorMessage(error: unknown, t: Translate): string {
  if (error instanceof APIError && error.code) {
    const translationKey = ERROR_KEY_BY_CODE[error.code];
    if (translationKey) {
      return t(translationKey);
    }
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return t("errors.genericRequestFailed");
}
