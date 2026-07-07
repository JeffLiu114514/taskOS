import type { CanonicalInput } from "@taskos/shared-schemas";
import { useI18n } from "../../i18n";

export function SourcePanel({
  sourceInput,
  traceability,
  provenance,
  loading,
}: {
  sourceInput?: CanonicalInput | null;
  traceability: Record<string, unknown>;
  provenance?: Record<string, unknown>;
  loading?: boolean;
}) {
  const { t } = useI18n();
  const sourceLabel =
    getString(sourceInput?.traceability as Record<string, unknown> | undefined, "source_label") ??
    getString(traceability, "source_label") ??
    getString(sourceInput?.thread as Record<string, unknown> | undefined, "thread_title") ??
    t("workItem.unknown");
  const provider =
    getString(sourceInput?.source as Record<string, unknown> | undefined, "provider") ??
    getString(sourceInput?.source as Record<string, unknown> | undefined, "connector_id") ??
    getString(provenance, "source") ??
    t("workItem.unknown");
  const deepLink =
    getString(traceability, "deep_link") ??
    getString(sourceInput?.traceability as Record<string, unknown> | undefined, "deep_link");
  const traceabilityLevel =
    getString(traceability, "traceability_level") ??
    getString(sourceInput?.visibility as Record<string, unknown> | undefined, "traceability_level") ??
    t("workItem.unknown");
  const rawSourceText =
    getString(sourceInput?.content as Record<string, unknown> | undefined, "raw_text_snapshot") ??
    getString(sourceInput?.content as Record<string, unknown> | undefined, "normalized_text");
  const sourceInputId = sourceInput?.input_id ?? getFirstStringArrayValue(provenance, "source_input_ids");

  return (
    <section className="drawer-section stack">
      <h4>{t("workItem.source")}</h4>
      <div className="key-value-grid">
        <div>
          <span className="muted-text">{t("workItem.sourceLabel")}</span>
          <strong>{sourceLabel}</strong>
        </div>
        <div>
          <span className="muted-text">{t("workItem.connector")}</span>
          <strong>{provider}</strong>
        </div>
        <div>
          <span className="muted-text">{t("workItem.traceabilityLevel")}</span>
          <strong>{traceabilityLevel}</strong>
        </div>
        <div>
          <span className="muted-text">{t("workItem.sourceInputId")}</span>
          <strong>{sourceInputId ?? t("workItem.none")}</strong>
        </div>
      </div>
      <div className="compact-stack">
        <strong>{t("workItem.deepLink")}</strong>
        {deepLink ? (
          <a href={deepLink} target="_blank" rel="noreferrer" className="text-link">
            {deepLink}
          </a>
        ) : (
          <span className="muted-text">{t("workItem.noDeepLink")}</span>
        )}
      </div>
      <div className="compact-stack">
        <strong>{t("workItem.rawSourceText")}</strong>
        {loading ? <p className="muted-text">{t("workItem.loadingSource")}</p> : null}
        {!loading ? <pre className="source-snapshot">{rawSourceText ?? t("workItem.noSourceText")}</pre> : null}
      </div>
    </section>
  );
}

function getString(record: Record<string, unknown> | undefined, key: string): string | null {
  if (!record) {
    return null;
  }
  const value = record[key];
  return typeof value === "string" && value.length > 0 ? value : null;
}

function getFirstStringArrayValue(record: Record<string, unknown> | undefined, key: string): string | null {
  if (!record) {
    return null;
  }
  const value = record[key];
  if (!Array.isArray(value)) {
    return null;
  }
  const first = value.find((item) => typeof item === "string" && item.length > 0);
  return typeof first === "string" ? first : null;
}
