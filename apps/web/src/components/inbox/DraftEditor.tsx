import type { WorkItemDraft } from "@taskos/shared-schemas";
import { formatDraftKindLabel, formatDraftStatusLabel } from "../../i18n/domainLabels";
import { useI18n } from "../../i18n";

export function DraftEditor({
  draft,
  title,
  kind,
  deadlineAt,
  startAt,
  endAt,
  duration,
  priority,
  errorMessage,
  onTitleChange,
  onKindChange,
  onDeadlineChange,
  onStartChange,
  onEndChange,
  onDurationChange,
  onPriorityChange,
  onSave,
  onConfirmTask,
  onConfirmEvent,
  onConfirmAndSchedule,
  onIgnore,
}: {
  draft: WorkItemDraft;
  title: string;
  kind: "task" | "event" | "unknown";
  deadlineAt: string;
  startAt: string;
  endAt: string;
  duration: number;
  priority: number;
  errorMessage?: string;
  onTitleChange: (value: string) => void;
  onKindChange: (value: "task" | "event" | "unknown") => void;
  onDeadlineChange: (value: string) => void;
  onStartChange: (value: string) => void;
  onEndChange: (value: string) => void;
  onDurationChange: (value: number) => void;
  onPriorityChange: (value: number) => void;
  onSave: () => void;
  onConfirmTask: () => void;
  onConfirmEvent: () => void;
  onConfirmAndSchedule: () => void;
  onIgnore: () => void;
}) {
  const { t } = useI18n();
  const constraints = getObject(draft.constraints);
  const hardConstraints = getStringList(constraints.hard_drafts);
  const softConstraints = getStringList(constraints.soft_drafts);
  const dependencies = getStringList(draft.dependencies);
  const suggestedProject = getStringValue(draft.project?.value);
  const suggestedRequester = getStringValue(draft.requester?.value);

  return (
    <div className="stack">
      <div className="section-header">
        <div className="compact-stack">
          <div className="inline-tags">
            <span className="badge badge-muted">{formatDraftKindLabel(t, draft.candidate_kind)}</span>
            <span className="badge badge-muted">{formatDraftStatusLabel(t, draft.status)}</span>
          </div>
          <h3>{title}</h3>
        </div>
      </div>

      <section className="drawer-section stack">
        <h4>{t("inbox.editor")}</h4>
        <div className="review-field-grid">
          <label className="field">
            <span>{t("inbox.kind")}</span>
            <select value={kind} onChange={(event) => onKindChange(event.target.value as "task" | "event" | "unknown")}>
              <option value="task">{formatDraftKindLabel(t, "task")}</option>
              <option value="event">{formatDraftKindLabel(t, "event")}</option>
              <option value="unknown">{formatDraftKindLabel(t, "unknown")}</option>
            </select>
          </label>
          <label className="field review-field-wide">
            <span>{t("inbox.titleField")}</span>
            <input value={title} onChange={(event) => onTitleChange(event.target.value)} />
          </label>
          <label className="field">
            <span>{t("inbox.deadline")}</span>
            <input type="datetime-local" value={deadlineAt} onChange={(event) => onDeadlineChange(event.target.value)} />
          </label>
          <label className="field">
            <span>{t("inbox.startAt")}</span>
            <input type="datetime-local" value={startAt} onChange={(event) => onStartChange(event.target.value)} />
          </label>
          <label className="field">
            <span>{t("inbox.endAt")}</span>
            <input type="datetime-local" value={endAt} onChange={(event) => onEndChange(event.target.value)} />
          </label>
          <label className="field">
            <span>{t("inbox.duration")}</span>
            <input type="number" value={duration} onChange={(event) => onDurationChange(Number(event.target.value))} />
          </label>
          <label className="field">
            <span>{t("inbox.priority")}</span>
            <input type="number" value={priority} onChange={(event) => onPriorityChange(Number(event.target.value))} />
          </label>
        </div>
      </section>

      <section className="drawer-section stack">
        <h4>{t("inbox.suggestedFields")}</h4>
        <div className="key-value-grid">
          <div>
            <span className="muted-text">{t("inbox.project")}</span>
            <strong>{suggestedProject ?? t("workItem.none")}</strong>
          </div>
          <div>
            <span className="muted-text">{t("inbox.requester")}</span>
            <strong>{suggestedRequester ?? t("workItem.none")}</strong>
          </div>
        </div>
      </section>

      <section className="drawer-section stack">
        <h4>{t("workItem.constraints")}</h4>
        <ConstraintRow title={t("workItem.hardConstraints")} items={hardConstraints} />
        <ConstraintRow title={t("workItem.softConstraints")} items={softConstraints} />
        <ConstraintRow title={t("workItem.dependencies")} items={dependencies} />
      </section>

      {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
      <div className="button-row">
        <button type="button" className="text-button" onClick={onSave}>
          {t("actions.save")}
        </button>
        <button type="button" className="primary-button" onClick={onConfirmTask}>
          {t("actions.confirmTask")}
        </button>
        <button type="button" className="primary-button secondary-button" onClick={onConfirmEvent}>
          {t("actions.confirmEvent")}
        </button>
        <button type="button" className="primary-button" onClick={onConfirmAndSchedule}>
          {t("actions.confirmAndSchedule")}
        </button>
        <button type="button" className="text-button" onClick={onIgnore}>
          {t("actions.ignore")}
        </button>
      </div>
    </div>
  );
}

function ConstraintRow({ title, items }: { title: string; items: string[] }) {
  const { t } = useI18n();
  return (
    <div className="compact-stack">
      <strong>{title}</strong>
      {items.length ? (
        <div className="inline-tags">
          {items.map((item) => (
            <span key={`${title}:${item}`} className="badge badge-muted">
              {item}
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

function getStringValue(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}
