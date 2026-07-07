import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, type ConnectorManifest, type LogFilters } from "../../api/client";
import {
  KNOWN_LOG_STAGES,
  formatConnectorDisplayName,
  formatLogSeverityLabel,
  formatLogStageLabel,
} from "../../i18n/domainLabels";
import { useI18n } from "../../i18n";
import { formatDateTimeForLocale } from "../../i18n/format";

type LogRecord = Awaited<ReturnType<typeof api.getLogs>>[number];

export function LogsDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { locale, t } = useI18n();
  const navigate = useNavigate();
  const [severity, setSeverity] = useState("");
  const [stage, setStage] = useState("");
  const [connectorId, setConnectorId] = useState("");
  const [relatedId, setRelatedId] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");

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
  const stageOptions = Array.from(new Set([...KNOWN_LOG_STAGES, ...logs.map((event) => event.stage)])).sort((left, right) =>
    formatLogStageLabel(t, left).localeCompare(formatLogStageLabel(t, right), locale),
  );
  const expandFirstResult = Boolean(severity || stage || connectorId || relatedId || since || until);

  return (
    <div className="drawer drawer-right drawer-wide logs-drawer">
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
      <section className="panel compact-stack">
        <div className="filter-row logs-filter-grid">
          <label className="field compact-field">
            <span>{t("logs.severity")}</span>
            <select
              aria-label={t("logs.severity")}
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
            >
              <option value="">{t("logs.all")}</option>
              <option value="debug">{formatLogSeverityLabel(t, "debug")}</option>
              <option value="info">{formatLogSeverityLabel(t, "info")}</option>
              <option value="warning">{formatLogSeverityLabel(t, "warning")}</option>
              <option value="error">{formatLogSeverityLabel(t, "error")}</option>
            </select>
          </label>
          <label className="field compact-field">
            <span>{t("logs.stage")}</span>
            <select aria-label={t("logs.stage")} value={stage} onChange={(event) => setStage(event.target.value)}>
              <option value="">{t("logs.all")}</option>
              {stageOptions.map((stageOption) => (
                <option key={stageOption} value={stageOption}>
                  {formatLogStageLabel(t, stageOption)}
                </option>
              ))}
            </select>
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
                  {formatConnectorDisplayName(t, manifest.connector_id, manifest.display_name)}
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
      </section>
      <div className="stack">
        {logsQuery.isPending ? <div className="panel log-state-card">{t("logs.loading")}</div> : null}
        {!logsQuery.isPending && logs.length === 0 ? (
          <div className="panel log-state-card">{t("logs.noResults")}</div>
        ) : null}
        {logs.map((event, index) => {
          const connectorLabel = resolveConnectorLabel(event, manifests, t);
          const relatedEntries = Object.entries(event.related_ids).filter(([, value]) => Boolean(value));
          return (
            <details key={event.id} className="panel compact-stack log-record" open={expandFirstResult && index === 0}>
              <summary className="log-summary">
                <span className="compact-stack">
                  <strong>{formatLogStageLabel(t, event.stage)}</strong>
                  <span>{event.message}</span>
                </span>
                <span className="inline-tags">
                  <span className="badge">{formatLogSeverityLabel(t, event.severity)}</span>
                  {connectorLabel ? <span className="badge">{connectorLabel}</span> : null}
                </span>
              </summary>
              <p className="muted-text log-record-meta">{formatDateTimeForLocale(locale, event.timestamp)}</p>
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
                    onClick={() => openRelatedRecord("input", event.related_ids.input_id!)}
                  >
                    {t("logs.openInput")}
                  </button>
                ) : null}
                {event.related_ids.draft_id ? (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => openRelatedRecord("draft", event.related_ids.draft_id!)}
                  >
                    {t("logs.openDraft")}
                  </button>
                ) : null}
                {event.related_ids.work_item_id ? (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => openRelatedRecord("work-item", event.related_ids.work_item_id!)}
                  >
                    {t("logs.openWorkItem")}
                  </button>
                ) : null}
                <button type="button" className="text-button" onClick={() => void copyError(event)}>
                  {t("logs.copyError")}
                </button>
              </div>
              <pre className="log-json">{JSON.stringify(event.details_json, null, 2)}</pre>
            </details>
          );
        })}
      </div>
    </div>
  );

  function openRelatedRecord(kind: "input" | "draft" | "work-item", id: string) {
    if (kind === "input") {
      navigate(`/inbox?inputId=${encodeURIComponent(id)}`);
    } else if (kind === "draft") {
      navigate(`/inbox?draftId=${encodeURIComponent(id)}`);
    } else {
      navigate(`/calendar?workItemId=${encodeURIComponent(id)}`);
    }
    onClose();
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

function resolveConnectorLabel(
  event: LogRecord,
  manifests: ConnectorManifest[],
  t?: (key: string) => string,
): string | null {
  const connectorId = extractConnectorId(event);
  if (!connectorId) {
    return null;
  }
  const manifest = manifests.find((item) => item.connector_id === connectorId);
  if (!manifest) {
    return connectorId;
  }
  return t ? formatConnectorDisplayName(t, manifest.connector_id, manifest.display_name) : manifest.display_name;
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
