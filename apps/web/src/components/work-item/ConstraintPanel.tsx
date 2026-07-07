import { useI18n } from "../../i18n";
import { formatReasonCodeLabel } from "../../i18n/reasonCodes";

export function ConstraintPanel({
  payload,
  estimatedDurationMin,
}: {
  payload: Record<string, unknown>;
  estimatedDurationMin?: number | null;
}) {
  const { t } = useI18n();
  const constraints = getObject(payload.constraints);
  const duration = getObject(payload.duration);
  const time = getObject(payload.time);
  const priority = getObject(payload.priority);

  const hardConstraints = getStringList(constraints.hard_drafts);
  const softConstraints = getStringList(constraints.soft_drafts);
  const dependencies = getStringList(payload.dependencies);
  const preferredWindows = getStringList(time.preferred_windows);
  const priorityReasons = getStringList(priority.reason_codes);
  const splittable = typeof duration.splittable === "boolean" ? duration.splittable : false;
  const minChunk = typeof duration.min_chunk_min === "number" ? duration.min_chunk_min : null;
  const hasContent =
    hardConstraints.length > 0 ||
    softConstraints.length > 0 ||
    dependencies.length > 0 ||
    preferredWindows.length > 0 ||
    priorityReasons.length > 0 ||
    Boolean(estimatedDurationMin) ||
    Boolean(minChunk);

  return (
    <section className="drawer-section stack">
      <h4>{t("workItem.constraints")}</h4>
      {hasContent ? (
        <>
          <div className="key-value-grid">
            <div>
              <span className="muted-text">{t("workItem.duration")}</span>
              <strong>{estimatedDurationMin ? `${estimatedDurationMin} min` : t("workItem.none")}</strong>
            </div>
            <div>
              <span className="muted-text">{t("workItem.durationPolicy")}</span>
              <strong>{splittable ? t("workItem.splittable") : t("workItem.singleBlock")}</strong>
            </div>
            <div>
              <span className="muted-text">{t("workItem.minChunk")}</span>
              <strong>{minChunk ? `${minChunk} min` : t("workItem.none")}</strong>
            </div>
          </div>
          <ConstraintList title={t("workItem.hardConstraints")} items={hardConstraints} />
          <ConstraintList title={t("workItem.softConstraints")} items={softConstraints} />
          <ConstraintList title={t("workItem.dependencies")} items={dependencies} />
          <ConstraintList title={t("workItem.preferredWindows")} items={preferredWindows} />
          <ConstraintList
            title={t("workItem.priorityReasons")}
            items={priorityReasons}
            formatItem={(item) => formatReasonCodeLabel(t, item)}
          />
        </>
      ) : (
        <p className="muted-text">{t("workItem.noConstraints")}</p>
      )}
    </section>
  );
}

function ConstraintList({
  title,
  items,
  formatItem,
}: {
  title: string;
  items: string[];
  formatItem?: (item: string) => string;
}) {
  const { t } = useI18n();
  return (
    <div className="compact-stack">
      <strong>{title}</strong>
      {items.length ? (
        <div className="inline-tags">
          {items.map((item) => (
            <span key={`${title}:${item}`} className="badge badge-muted">
              {formatItem ? formatItem(item) : item}
            </span>
          ))}
        </div>
      ) : (
        <span className="muted-text">{t("workItem.noneListed")}</span>
      )}
    </div>
  );
}

function getObject(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

function getStringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .map((item) => {
      if (typeof item === "string") {
        return item;
      }
      if (item && typeof item === "object") {
        const record = item as Record<string, unknown>;
        if (typeof record.label === "string") return record.label;
        if (typeof record.title === "string") return record.title;
        if (typeof record.id === "string") return record.id;
        return JSON.stringify(record);
      }
      return null;
    })
    .filter((item): item is string => Boolean(item));
}
