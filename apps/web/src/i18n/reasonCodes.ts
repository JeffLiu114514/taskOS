type Translate = (key: string) => string;

const REASON_CODE_PREFIX = "reasonCodes.labels.";

export function formatReasonCodeLabel(t: Translate, code: string): string {
  const translationKey = `${REASON_CODE_PREFIX}${code}`;
  const translated = t(translationKey);
  if (translated !== translationKey) {
    return translated;
  }
  return code
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
