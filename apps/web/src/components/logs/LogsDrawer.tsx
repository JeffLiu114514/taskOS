import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type ConnectorManifest, type LogFilters } from "../../api/client";
import { useI18n } from "../../i18n";

type LogRecord = Awaited<ReturnType<typeof api.getLogs>>[number];

type RelatedOverlayState = {
  title: string;
  id: string;
  status: "loading" | "ready" | "error";
  payload?: unknown;
  error?: string;
};

export function LogsDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const [severity, setSeverity] = useState("");
  const [stage, setStage] = useState("");
  const [connectorId, setConnectorId] = useState("");
  const [relatedId, setRelatedId] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [recordOverlay, setRecordOverlay] = useState<RelatedOverlayState | null>(null);

  const filters: LogFilters = {
    severity: severity || undefined,
    stage: stage || undefined,
    connectorId: connectorId || undefined,
    relatedId: relatedId || undefined,
    since: toApiDateTime(since),
    until: toApiDateTime(until),
  };

  const logsQuery = useQuery({
    queryKey: ["logs", severity, stage, connectorId, relatedId, since, until],
    queryFn: () => api.getLogs(filters),
    enabled: open,
  });

  const manifestsQuery = useQuery({
    queryKey: ["connectors", "manifests"],
    queryFn: api.getConnectorManifests,
    enabled: open,
  });

  if (!open) return null;

  const logs = logsQuery.data ?? [];
  const manifests = manifestsQuery.data ?? [];
  const expandFirstResult = Boolean(severity || stage || connectorId || relatedId || since || until);

  return (
    <>
      <div className="drawer drawer-right drawer-wide">
        <div className="section-header">
          <h3>{t("logs.title")}</h3>
          <div className="button-row">
            <button type="button" className="primary-button" onClick={() => void handleExport(filters)}>
              {t("logs.exportBundle")}
            </button>
            <button type="button" className="text-button" onClick={onClose}>
              {t("actions.cancel")}
            </button>
          </div>
        </div>
        <div className="filter-row">
          <label className="field compact-field">
            <span>{t("logs.severity")}</span>
            <select
              aria-label={t("logs.severity")}
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
            >
              <option value="">{t("logs.all")}</option>
              <option value="debug">debug</option>
              <option value="info">info</option>
              <option value="warning">warning</option>
              <option value="error">error</option>
            </select>
          </label>
          <label className="field compact-field">
            <span>{t("logs.stage")}</span>
            <input aria-label={t("logs.stage")} value={stage} onChange={(event) => setStage(event.target.value)} />
          </label>
          <label className="field compact-field">
            <span>{t("logs.sourceConnector")}</span>
            <select
              aria-label={t("logs.sourceConnector")}
              value={connectorId}
              onChange={(event) => setConnectorId(event.target.value)}
            >
              <option value="">{t("logs.all")}</option>
              {manifests.map((manifest) => (
                <option key={manifest.connector_id} value={manifest.connector_id}>
                  {manifest.display_name}
                </option>
              ))}
            </select>
          </label>
          <label className="field compact-field">
            <span>{t("logs.relatedId")}</span>
            <input
              aria-label={t("logs.relatedId")}
              value={relatedId}
              onChange={(event) => setRelatedId(event.target.value)}
            />
          </label>
          <label className="field compact-field">
            <span>{t("logs.timeFrom")}</span>
            <input
              aria-label={t("logs.timeFrom")}
              type="datetime-local"
              value={since}
              onChange={(event) => setSince(event.target.value)}
            />
          </label>
          <label className="field compact-field">
            <span>{t("logs.timeTo")}</span>
            <input
              aria-label={t("logs.timeTo")}
              type="datetime-local"
              value={until}
              onChange={(event) => setUntil(event.target.value)}
            />
          </label>
        </div>
        <div className="stack">
          {logsQuery.isPending ? <p>{t("logs.loading")}</p> : null}
          {!logsQuery.isPending && logs.length === 0 ? <p>{t("logs.noResults")}</p> : null}
          {logs.map((event, index) => {
            const connectorLabel = resolveConnectorLabel(event, manifests);
            const relatedEntries = Object.entries(event.related_ids).filter(([, value]) => Boolean(value));
            return (
              <details key={event.id} className="panel compact-stack" open={expandFirstResult && index === 0}>
                <summary className="log-summary">
                  <span className="compact-stack">
                    <strong>{event.stage}</strong>
                    <span>{event.message}</span>
                  </span>
                  <span className="inline-tags">
                    <span className="badge">{event.severity}</span>
                    {connectorLabel ? <span className="badge">{connectorLabel}</span> : null}
                  </span>
                </summary>
                <p>{new Date(event.timestamp).toLocaleString()}</p>
                {relatedEntries.length ? (
                  <div className="compact-stack">
                    <strong>{t("logs.relatedId")}</strong>
                    <div className="inline-tags">
                      {relatedEntries.map(([key, value]) => (
                        <span key={`${event.id}:${key}`} className="badge">
                          {key}: {value}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
                <div className="button-row">
                  {event.related_ids.input_id ? (
                    <button
                      type="button"
                      className="text-button"
                      onClick={() => void openRelatedRecord("input", event.related_ids.input_id!)}
                    >
                      {t("logs.openInput")}
                    </button>
                  ) : null}
                  {event.related_ids.draft_id ? (
                    <button
                      type="button"
                      className="text-button"
                      onClick={() => void openRelatedRecord("draft", event.related_ids.draft_id!)}
                    >
                      {t("logs.openDraft")}
                    </button>
                  ) : null}
                  {event.related_ids.work_item_id ? (
                    <button
                      type="button"
                      className="text-button"
                      onClick={() => void openRelatedRecord("work-item", event.related_ids.work_item_id!)}
                    >
                      {t("logs.openWorkItem")}
                    </button>
                  ) : null}
                  <button type="button" className="text-button" onClick={() => void copyError(event)}>
                    {t("logs.copyError")}
                  </button>
                </div>
                <pre>{JSON.stringify(event.details_json, null, 2)}</pre>
              </details>
            );
          })}
        </div>
      </div>
      {recordOverlay ? (
        <div className="overlay-backdrop">
          <div className="overlay-card">
            <div className="section-header">
              <h3>
                {recordOverlay.title} · {recordOverlay.id}
              </h3>
              <button type="button" className="text-button" onClick={() => setRecordOverlay(null)}>
                {t("actions.cancel")}
              </button>
            </div>
            {recordOverlay.status === "loading" ? <p>{t("logs.loadingRelated")}</p> : null}
            {recordOverlay.status === "error" ? <p className="error-text">{recordOverlay.error}</p> : null}
            {recordOverlay.status === "ready" ? <pre>{JSON.stringify(recordOverlay.payload, null, 2)}</pre> : null}
          </div>
        </div>
      ) : null}
    </>
  );

  async function openRelatedRecord(kind: "input" | "draft" | "work-item", id: string) {
    const titleByKind = {
      input: t("logs.openInput"),
      draft: t("logs.openDraft"),
      "work-item": t("logs.openWorkItem"),
    } as const;
    setRecordOverlay({ title: titleByKind[kind], id, status: "loading" });
    try {
      const payload =
        kind === "input"
          ? await api.getInput(id)
          : kind === "draft"
            ? await api.getDraft(id)
            : await api.getWorkItem(id);
      setRecordOverlay({ title: titleByKind[kind], id, status: "ready", payload });
    } catch (error) {
      setRecordOverlay({
        title: titleByKind[kind],
        id,
        status: "error",
        error: error instanceof Error ? error.message : String(error),
      });
    }
  }
}

async function copyError(event: LogRecord) {
  const payload = JSON.stringify(
    {
      timestamp: event.timestamp,
      severity: event.severity,
      stage: event.stage,
      message: event.message,
      related_ids: event.related_ids,
      details_json: event.details_json,
    },
    null,
    2,
  );
  if (typeof navigator !== "undefined" && navigator.clipboard) {
    await navigator.clipboard.writeText(payload);
  }
}

async function handleExport(filters: LogFilters) {
  const bundle = await api.exportDebugBundle(filters);
  const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "taskos-debug-bundle.json";
  link.click();
  URL.revokeObjectURL(url);
}

function toApiDateTime(value: string): string | undefined {
  if (!value) {
    return undefined;
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return undefined;
  }
  return parsed.toISOString();
}

function resolveConnectorLabel(event: LogRecord, manifests: ConnectorManifest[]): string | null {
  const connectorId = extractConnectorId(event);
  if (!connectorId) {
    return null;
  }
  return manifests.find((manifest) => manifest.connector_id === connectorId)?.display_name ?? connectorId;
}

function extractConnectorId(event: LogRecord): string | null {
  const detailsValue = event.details_json.connector_id;
  if (typeof detailsValue === "string" && detailsValue.length > 0) {
    return detailsValue;
  }
  const relatedConnector = event.related_ids.connector_id;
  if (relatedConnector) {
    return relatedConnector;
  }
  const instanceId = event.related_ids.connector_instance_id;
  if (instanceId) {
    return instanceId.split(":", 1)[0] ?? null;
  }
  return null;
}
