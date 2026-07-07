export type AppLocale = "zh-CN" | "en-US";

export function formatDateTimeForLocale(
  locale: AppLocale,
  value: string | Date,
): string {
  return new Date(value).toLocaleString(locale);
}

export function formatTimeForLocale(
  locale: AppLocale,
  value: string | Date,
): string {
  return new Date(value).toLocaleTimeString(locale);
}

export function formatWeekdayForLocale(
  locale: AppLocale,
  value: string | Date,
): string {
  return new Date(value).toLocaleDateString(locale, { weekday: "short" });
}

export function formatMonthDayForLocale(
  locale: AppLocale,
  value: string | Date,
): string {
  return new Date(value).toLocaleDateString(locale, { month: "short", day: "numeric" });
}
