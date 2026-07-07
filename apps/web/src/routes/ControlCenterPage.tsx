import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ConnectorManifest } from "../api/client";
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
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.patchConnectorInstance(id, { enabled }),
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
          {manifestsQuery.data?.map((manifest) => {
            const connectorId = manifest.connector_id;
            const status = statusQuery.data?.find((item) => item.connector_id === connectorId);
            const instances = instancesQuery.data?.filter((item) => item.connector_id === connectorId) ?? [];
            return (
              <div key={connectorId} className="panel subpanel">
                <strong>{manifest.display_name}</strong>
                <p>{status?.status ?? manifest.status}</p>
                <small>{manifest.category}</small>
                <p>Capture: {manifest.capture_modes.join(", ")}</p>
                <p>Outputs: {manifest.outputs.join(", ")}</p>
                {instances.map((instance) => (
                  <div key={instance.id} className="panel small-card">
                    <strong>{instance.account_label}</strong>
                    <label className="setting-row">
                      <span>Enabled</span>
                      <input
                        type="checkbox"
                        checked={instance.enabled}
                        onChange={(event) =>
                          instanceMutation.mutate({ id: instance.id, enabled: event.target.checked })
                        }
                      />
                    </label>
                    <p>
                      Polling:{" "}
                      {manifest.supports_polling
                        ? `${instance.polling_interval_min ?? "manual"} min`
                        : "manual-only"}
                    </p>
                    <div className="button-row">
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => syncMutation.mutate(instance.id)}
                      >
                        Sync now
                      </button>
                    </div>
                    {instance.last_sync_at ? (
                      <small>Last sync: {new Date(instance.last_sync_at).toLocaleString()}</small>
                    ) : null}
                    {instance.last_error ? <p className="error-text">{instance.last_error}</p> : null}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      ) : null}
      {tab === "rules" ? (
        <div className="stack">
          <section className="panel subpanel">
            <h4>Active</h4>
            {activeRulesQuery.data?.map((rule) => (
              <div key={rule.id}>
                <strong>{rule.title}</strong>
                <p>{rule.rule_kind}</p>
              </div>
            ))}
          </section>
          <section className="panel subpanel">
            <h4>Drafts</h4>
            {draftsQuery.data?.map((rule) => (
              <div key={rule.id}>
                <strong>{rule.title}</strong>
                <p>{rule.rule_kind}</p>
              </div>
            ))}
          </section>
        </div>
      ) : null}
      {tab === "models" ? (
        <div className="stack">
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
          <div className="panel subpanel">
            <strong>Ollama</strong>
            <p>v0.1 path reserved. MVP keeps mock extraction as the default provider.</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
