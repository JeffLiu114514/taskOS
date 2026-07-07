import type { WorkItemDraft } from "@taskos/shared-schemas";
import { formatDraftKindLabel, formatDraftStatusLabel } from "../../i18n/domainLabels";
import { useI18n } from "../../i18n";

export function DraftList({
  drafts,
  selectedDraftId,
  loading,
  onSelect,
}: {
  drafts: WorkItemDraft[];
  selectedDraftId?: string | null;
  loading: boolean;
  onSelect: (draft: WorkItemDraft) => void;
}) {
  const { t } = useI18n();

  return (
    <section className="panel">
      <div className="section-header">
        <h2>{t("inbox.title")}</h2>
        <span className="muted-text">{drafts.length}</span>
      </div>
      <div className="stack">
        {loading ? <p className="muted-text">{t("inbox.loading")}</p> : null}
        {!loading && drafts.length === 0 ? <p>{t("inbox.empty")}</p> : null}
        {!loading
          ? drafts.map((draft) => {
              const selected = selectedDraftId === draft.draft_id;
              const title = getStringValue(draft.title.value) ?? t("workItem.unknown");
              const sourceLabel = getStringField(draft.traceability, "source_label") ?? t("workItem.unknown");
              const titleConfidence = getNumericField(draft.title, "confidence");
              return (
                <button
                  key={draft.draft_id}
                  type="button"
                  className={`panel small-card draft-card${selected ? " selected-card" : ""}`}
                  onClick={() => onSelect(draft)}
                >
                  <div className="section-header compact-header">
                    <strong className="draft-card-title">{title}</strong>
                    <div className="inline-tags">
                      <span className="badge badge-muted">{formatDraftKindLabel(t, draft.candidate_kind)}</span>
                      <span className="badge badge-muted">{formatDraftStatusLabel(t, draft.status)}</span>
                    </div>
                  </div>
                  <div className="draft-card-meta">
                    <div className="draft-card-source">
                      <span className="muted-text">{t("inbox.sourceLabel")}</span>
                      <span className="draft-card-source-value">{sourceLabel}</span>
                    </div>
                    <div className="draft-card-confidence">
                      <span className="muted-text">{t("inbox.confidence")}</span>
                      <span>{formatConfidence(titleConfidence)}</span>
                    </div>
                  </div>
                </button>
              );
            })
          : null}
      </div>
    </section>
  );
}

function getStringValue(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function getStringField(record: Record<string, unknown>, key: string): string | null {
  const value = record[key];
  return typeof value === "string" && value.length > 0 ? value : null;
}

function getNumericField(record: Record<string, unknown>, key: string): number | null {
  const value = record[key];
  return typeof value === "number" ? value : null;
}

function formatConfidence(value: number | null) {
  if (value == null) {
    return "-";
  }
  return `${Math.round(value * 100)}%`;
}
