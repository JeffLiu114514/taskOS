import type { CanonicalInput, WorkItemDraft } from "@taskos/shared-schemas";
import { useI18n } from "../../i18n";

export function EvidencePanel({
  draft,
  sourceInput,
  loading,
}: {
  draft: WorkItemDraft;
  sourceInput?: CanonicalInput | null;
  loading?: boolean;
}) {
  const { t } = useI18n();
  const rawSourceText =
    getStringField(sourceInput?.content as Record<string, unknown> | undefined, "raw_text_snapshot") ??
    getStringField(sourceInput?.content as Record<string, unknown> | undefined, "normalized_text");
  const sourceLabel =
    getStringField(sourceInput?.traceability as Record<string, unknown> | undefined, "source_label") ??
    getStringField(draft.traceability, "source_label") ??
    t("workItem.unknown");
  const traceabilityLevel =
    getStringField(draft.traceability, "traceability_level") ??
    getStringField(sourceInput?.visibility as Record<string, unknown> | undefined, "traceability_level") ??
    t("workItem.unknown");
  const sourceInputId = draft.source_input_ids[0] ?? sourceInput?.input_id ?? t("workItem.none");
  const evidenceItems = draft.evidence.filter((item) => typeof item.quote === "string" && item.quote.length > 0);
  const confidenceRows = [
    { label: t("inbox.titleConfidence"), value: getNumericField(draft.title, "confidence") },
    { label: t("inbox.kindConfidence"), value: getNumericField(draft.item_kind, "confidence") },
    { label: t("inbox.durationConfidence"), value: getNumericField(draft.duration, "confidence") },
  ];

  return (
    <div className="stack">
      <section className="drawer-section stack">
        <h4>{t("inbox.source")}</h4>
        <div className="key-value-grid">
          <div>
            <span className="muted-text">{t("inbox.sourceLabel")}</span>
            <strong>{sourceLabel}</strong>
          </div>
          <div>
            <span className="muted-text">{t("inbox.traceability")}</span>
            <strong>{traceabilityLevel}</strong>
          </div>
          <div>
            <span className="muted-text">{t("inbox.sourceInputIds")}</span>
            <strong>{sourceInputId}</strong>
          </div>
        </div>
      </section>

      <section className="drawer-section stack">
        <h4>{t("inbox.rawText")}</h4>
        {loading ? <p className="muted-text">{t("workItem.loadingSource")}</p> : null}
        {!loading ? <pre className="source-snapshot">{rawSourceText ?? t("workItem.noSourceText")}</pre> : null}
      </section>

      <section className="drawer-section stack">
        <h4>{t("inbox.evidence")}</h4>
        {evidenceItems.length ? (
          <div className="stack evidence-list">
            {evidenceItems.map((item) => (
              <div key={String(item.evidence_id)} className="evidence-card">
                <strong>{String(item.evidence_id)}</strong>
                <p>{String(item.quote)}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted-text">{t("inbox.noEvidence")}</p>
        )}
      </section>

      <section className="drawer-section stack">
        <h4>{t("inbox.confidence")}</h4>
        <div className="inline-tags">
          {confidenceRows.map((row) => (
            <span key={row.label} className="badge badge-muted">
              {row.label}: {formatConfidence(row.value)}
            </span>
          ))}
        </div>
      </section>
    </div>
  );
}

function getStringField(record: Record<string, unknown> | undefined, key: string): string | null {
  if (!record) {
    return null;
  }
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
