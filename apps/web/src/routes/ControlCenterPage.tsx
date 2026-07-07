import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useI18n } from "../i18n";
import { HelpTooltip } from "../components/help/HelpTooltip";
import { indexTooltipRegistry } from "../help/tooltipRegistry";

export function ControlCenterPage() {
  const { t } = useI18n();
  const [tab, setTab] = useState<"sources" | "rules" | "models">("sources");
  const queryClient = useQueryClient();
  const manifestsQuery = useQuery({ queryKey: ["connectors", "manifests"], queryFn: api.getConnectorManifests });
  const statusQuery = useQuery({ queryKey: ["connectors", "status"], queryFn: api.getConnectorStatus });
  const instancesQuery = useQuery({ queryKey: ["connectors", "instances"], queryFn: api.getConnectorInstances });
  const draftsQuery = useQuery({ queryKey: ["rule-drafts"], queryFn: api.getRuleDrafts });
  const activeRulesQuery = useQuery({ queryKey: ["rules"], queryFn: api.getActiveRules });
  const settingsQuery = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  const helpQuery = useQuery({ queryKey: ["help", "tooltips"], queryFn: api.getHelpTooltips });
  const presetMutation = useMutation({
    mutationFn: (value: string) => api.patchSetting("models.active_preset", value),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });
  const instanceMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => api.patchConnectorInstance(id, { enabled }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["connectors", "instances"] }),
        queryClient.invalidateQueries({ queryKey: ["connectors", "status"] }),
      ]);
    },
  });
  const syncMutation = useMutation({
    mutationFn: (instanceId: string) => api.syncConnectorInstance(instanceId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["connectors", "instances"] }),
        queryClient.invalidateQueries({ queryKey: ["connectors", "status"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
  });

  const modelPreset = settingsQuery.data?.find((item) => item.key === "models.active_preset")?.value_json as
    | string
    | undefined;
  const tooltips = indexTooltipRegistry(helpQuery.data ?? []);
  const sourceLoading = manifestsQuery.isPending || statusQuery.isPending || instancesQuery.isPending;

  return (
    <div className="panel full-height">
      <div className="section-header">
        <h2>{t("controlCenter.title")}</h2>
      </div>
      <div className="segmented-control">
        <button type="button" className={tab === "sources" ? "active" : ""} onClick={() => setTab("sources")}>
          {t("controlCenter.sources")}
        </button>
        <button type="button" className={tab === "rules" ? "active" : ""} onClick={() => setTab("rules")}>
          {t("controlCenter.rules")}
        </button>
        <button type="button" className={tab === "models" ? "active" : ""} onClick={() => setTab("models")}>
          {t("controlCenter.models")}
        </button>
      </div>
      {tab === "sources" ? (
        <div className="stack">
          {sourceLoading ? <p className="muted-text">{t("controlCenter.loadingSources")}</p> : null}
          {!sourceLoading
            ? manifestsQuery.data?.map((manifest) => {
                const connectorId = manifest.connector_id;
                const status = statusQuery.data?.find((item) => item.connector_id === connectorId);
                const instances = instancesQuery.data?.filter((item) => item.connector_id === connectorId) ?? [];
                const statusValue = status?.status ?? manifest.status;
                return (
                  <section key={connectorId} className="source-card">
                    <div className="source-header">
                      <div className="compact-stack">
                        <div className="inline-tags">
                          <strong>{manifest.display_name}</strong>
                          <span className={`status-pill status-${statusValue}`}>{formatStatus(statusValue, t)}</span>
                        </div>
                        <span className="muted-text">{manifest.category}</span>
                      </div>
                    </div>
                    <div className="source-meta">
                      <div>
                        <span className="muted-text">{t("controlCenter.capture")}</span>
                        <strong>{manifest.capture_modes.join(", ")}</strong>
                      </div>
                      <div>
                        <span className="muted-text">{t("controlCenter.outputs")}</span>
                        <strong>{manifest.outputs.join(", ")}</strong>
                      </div>
                    </div>
                    {instances.map((instance) => (
                      <div key={instance.id} className="source-instance">
                        <div className="toggle-row">
                          <div className="compact-stack">
                            <strong>{instance.account_label}</strong>
                            {instance.last_error ? <span className="error-text">{instance.last_error}</span> : null}
                          </div>
                          <label className="toggle-row toggle-inline">
                            <span>{t("controlCenter.enabledLabel")}</span>
                            <input
                              type="checkbox"
                              checked={instance.enabled}
                              onChange={(event) =>
                                instanceMutation.mutate({ id: instance.id, enabled: event.target.checked })
                              }
                            />
                          </label>
                        </div>
                        <div className="source-meta">
                          <div>
                            <span className="muted-text">{t("controlCenter.polling")}</span>
                            <strong>
                              {manifest.supports_polling
                                ? `${instance.polling_interval_min ?? 15} min`
                                : t("controlCenter.manualOnly")}
                            </strong>
                          </div>
                          <div>
                            <span className="muted-text">{t("controlCenter.lastSync")}</span>
                            <strong>
                              {instance.last_sync_at ? new Date(instance.last_sync_at).toLocaleString() : "-"}
                            </strong>
                          </div>
                        </div>
                        <div className="button-row">
                          <button type="button" className="text-button" onClick={() => syncMutation.mutate(instance.id)}>
                            {t("actions.syncNow")}
                          </button>
                        </div>
                      </div>
                    ))}
                  </section>
                );
              })
            : null}
        </div>
      ) : null}
      {tab === "rules" ? (
        <div className="stack">
          <section className="source-card">
            <h4>{t("controlCenter.active")}</h4>
            {activeRulesQuery.isPending ? <p className="muted-text">{t("controlCenter.loadingRules")}</p> : null}
            {!activeRulesQuery.isPending && !(activeRulesQuery.data?.length ?? 0) ? (
              <p className="muted-text">{t("controlCenter.noActiveRules")}</p>
            ) : null}
            {activeRulesQuery.data?.map((rule) => (
              <div key={rule.id} className="compact-stack">
                <strong>{rule.title}</strong>
                <span className="muted-text">{rule.rule_kind}</span>
              </div>
            ))}
          </section>
          <section className="source-card">
            <h4>{t("controlCenter.draftRules")}</h4>
            {draftsQuery.isPending ? <p className="muted-text">{t("controlCenter.loadingRules")}</p> : null}
            {!draftsQuery.isPending && !(draftsQuery.data?.length ?? 0) ? (
              <p className="muted-text">{t("controlCenter.noDraftRules")}</p>
            ) : null}
            {draftsQuery.data?.map((rule) => (
              <div key={rule.id} className="compact-stack">
                <strong>{rule.title}</strong>
                <span className="muted-text">{rule.rule_kind}</span>
              </div>
            ))}
          </section>
        </div>
      ) : null}
      {tab === "models" ? (
        <div className="stack">
          <div className="source-card">
            <div className="source-header">
              <div className="compact-stack">
                <strong>{t("controlCenter.currentPreset")}</strong>
                <span className="muted-text">{modelPreset ?? "local_cheap"}</span>
              </div>
            </div>
            <div className="setting-row">
              <div className="setting-label">
                <span>models.active_preset</span>
                {tooltips["models.active_preset"] ? (
                  <HelpTooltip
                    title={tooltips["models.active_preset"].title}
                    body={tooltips["models.active_preset"].body}
                  />
                ) : null}
              </div>
              <select value={modelPreset ?? "local_cheap"} onChange={(event) => presetMutation.mutate(event.target.value)}>
                <option value="local_cheap">Local Cheap</option>
                <option value="balanced">Balanced</option>
                <option value="quality_first">Quality First</option>
                <option value="manual">Manual</option>
              </select>
            </div>
          </div>
          <div className="source-card">
            <strong>Ollama</strong>
            <p className="muted-text">v0.1 path reserved. MVP keeps mock extraction as the default provider.</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function formatStatus(
  status: string,
  t: (key: string) => string,
) {
  if (status === "enabled") return t("controlCenter.statusEnabled");
  if (status === "error") return t("controlCenter.statusError");
  return t("controlCenter.statusDisabled");
}
