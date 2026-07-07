import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useI18n } from "../i18n";
import { HelpTooltip } from "../components/help/HelpTooltip";
import { indexTooltipRegistry } from "../help/tooltipRegistry";

const MANUAL_STAGE_FIELDS = [
  { stage: "candidate_detection", key: "models.manual_candidate_detection_model" },
  { stage: "work_item_extraction", key: "models.manual_work_item_extraction_model" },
  { stage: "rule_compiler", key: "models.manual_rule_compiler_model" },
  { stage: "schedule_explanation", key: "models.manual_schedule_explanation_model" },
] as const;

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
  const modelStatusQuery = useQuery({
    queryKey: ["models", "status"],
    queryFn: api.getModelStatus,
    enabled: tab === "models",
  });
  const settingMutation = useMutation({
    mutationFn: ({ key, value }: { key: string; value: unknown }) => api.patchSetting(key, value),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settings"] }),
        queryClient.invalidateQueries({ queryKey: ["models", "status"] }),
      ]);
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

  const settingsMap = useMemo(() => {
    return new Map((settingsQuery.data ?? []).map((item) => [item.key, item.value_json]));
  }, [settingsQuery.data]);
  const modelPreset = (settingsMap.get("models.active_preset") as string | undefined) ?? "local_cheap";
  const providerBackend = (settingsMap.get("models.provider_backend") as string | undefined) ?? "mock";
  const ollamaBaseUrl = (settingsMap.get("models.ollama_base_url") as string | undefined) ?? "http://127.0.0.1:11434";
  const tooltips = indexTooltipRegistry(helpQuery.data ?? []);
  const sourceLoading = manifestsQuery.isPending || statusQuery.isPending || instancesQuery.isPending;
  const modelsLoading = settingsQuery.isPending || helpQuery.isPending || modelStatusQuery.isPending;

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
                        <span className="muted-text">{formatConnectorCategory(manifest.category, t)}</span>
                      </div>
                    </div>
                    <div className="source-meta">
                      <div>
                        <span className="muted-text">{t("controlCenter.capture")}</span>
                        <strong>{manifest.capture_modes.map((mode) => formatCaptureMode(mode, t)).join(", ")}</strong>
                      </div>
                      <div>
                        <span className="muted-text">{t("controlCenter.outputs")}</span>
                        <strong>{manifest.outputs.map((output) => formatOutputKind(output, t)).join(", ")}</strong>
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
          {modelsLoading ? <p className="muted-text">{t("controlCenter.loadingModels")}</p> : null}
          <div className="source-card">
            <div className="source-header">
              <div className="compact-stack">
                <strong>{t("controlCenter.currentPreset")}</strong>
                <span className="muted-text">{formatPresetLabel(modelPreset, t)}</span>
              </div>
              <div className="compact-stack models-header-meta">
                <strong>{t("controlCenter.currentBackend")}</strong>
                <span className="muted-text">{formatBackendLabel(providerBackend, t)}</span>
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
              <select value={modelPreset} onChange={(event) => settingMutation.mutate({ key: "models.active_preset", value: event.target.value })}>
                <option value="local_cheap">Local Cheap</option>
                <option value="balanced">Balanced</option>
                <option value="quality_first">Quality First</option>
                <option value="manual">Manual</option>
              </select>
            </div>
            <div className="setting-row">
              <div className="setting-label">
                <span>{t("controlCenter.providerBackend")}</span>
                {tooltips["models.provider_backend"] ? (
                  <HelpTooltip
                    title={tooltips["models.provider_backend"].title}
                    body={tooltips["models.provider_backend"].body}
                  />
                ) : null}
              </div>
              <select
                value={providerBackend}
                onChange={(event) => settingMutation.mutate({ key: "models.provider_backend", value: event.target.value })}
              >
                <option value="mock">{t("controlCenter.backendMock")}</option>
                <option value="ollama">{t("controlCenter.backendOllama")}</option>
              </select>
            </div>
            <p className="muted-text">
              {providerBackend === "ollama" ? t("controlCenter.providerNoteOllama") : t("controlCenter.providerNoteMock")}
            </p>
          </div>
          {modelPreset === "manual" ? (
            <section className="source-card">
              <h4>{t("controlCenter.manualStageModels")}</h4>
              <div className="model-stage-grid">
                {MANUAL_STAGE_FIELDS.map((field) => (
                  <ModelTextSettingRow
                    key={field.key}
                    label={formatStageLabel(field.stage, t)}
                    value={String(settingsMap.get(field.key) ?? "")}
                    tooltip={tooltips[field.key]}
                    onSave={(value) => settingMutation.mutate({ key: field.key, value })}
                  />
                ))}
              </div>
            </section>
          ) : null}
          <section className="source-card">
            <div className="source-header">
              <strong>{t("controlCenter.effectiveRouting")}</strong>
              <button type="button" className="text-button" onClick={() => modelStatusQuery.refetch()}>
                {t("controlCenter.checkConnection")}
              </button>
            </div>
            {!modelStatusQuery.data?.stages?.length ? <p className="muted-text">{t("controlCenter.noModels")}</p> : null}
            {modelStatusQuery.data?.stages?.map((item) => (
              <div key={item.stage} className="model-stage-row">
                <div className="compact-stack">
                  <strong>{formatStageLabel(item.stage, t)}</strong>
                  <span className="muted-text">{item.stage}</span>
                </div>
                <div className="compact-stack model-stage-meta">
                  <strong>{item.model_name}</strong>
                  <span className="muted-text">
                    {item.source === "manual" ? t("controlCenter.sourceManual") : t("controlCenter.sourcePreset")}
                  </span>
                </div>
              </div>
            ))}
          </section>
          <section className="source-card">
            <div className="source-header">
              <div className="compact-stack">
                <strong>{t("controlCenter.ollamaCardTitle")}</strong>
                <span className="muted-text">{t("controlCenter.ollamaHealth")}</span>
              </div>
              <span
                className={`status-pill ${modelStatusQuery.data?.ollama?.healthy ? "status-enabled" : "status-error"}`}
              >
                {modelStatusQuery.data?.ollama?.healthy
                  ? t("controlCenter.ollamaHealthy")
                  : t("controlCenter.ollamaUnavailable")}
              </span>
            </div>
            <ModelTextSettingRow
              label={t("controlCenter.ollamaBaseUrl")}
              value={ollamaBaseUrl}
              tooltip={tooltips["models.ollama_base_url"]}
              onSave={(value) => settingMutation.mutate({ key: "models.ollama_base_url", value })}
            />
            {modelStatusQuery.data?.ollama?.error ? <p className="error-text">{modelStatusQuery.data.ollama.error}</p> : null}
            <div className="source-meta">
              <div>
                <span className="muted-text">{t("controlCenter.ollamaModels")}</span>
                <strong>{modelStatusQuery.data?.ollama?.available_models?.join(", ") || "-"}</strong>
              </div>
              <div>
                <span className="muted-text">{t("controlCenter.lastSync")}</span>
                <strong>
                  {modelStatusQuery.data?.ollama?.checked_at
                    ? new Date(modelStatusQuery.data.ollama.checked_at).toLocaleString()
                    : "-"}
                </strong>
              </div>
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}

function ModelTextSettingRow({
  label,
  value,
  onSave,
  tooltip,
}: {
  label: string;
  value: string;
  onSave: (value: string) => void;
  tooltip?: { title: Record<"zh-CN" | "en-US", string>; body: Record<"zh-CN" | "en-US", string> };
}) {
  const { t } = useI18n();
  const [draft, setDraft] = useState(value);

  useEffect(() => {
    setDraft(value);
  }, [value]);

  return (
    <div className="setting-row model-setting-row">
      <div className="setting-label">
        <span>{label}</span>
        {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
      </div>
      <div className="setting-input-stack">
        <input value={draft} onChange={(event) => setDraft(event.target.value)} />
        <button type="button" className="text-button" onClick={() => onSave(draft)}>
          {t("actions.save")}
        </button>
      </div>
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

function formatStageLabel(stage: string, t: (key: string) => string) {
  if (stage === "candidate_detection") return t("controlCenter.stageCandidateDetection");
  if (stage === "work_item_extraction") return t("controlCenter.stageWorkItemExtraction");
  if (stage === "rule_compiler") return t("controlCenter.stageRuleCompiler");
  return t("controlCenter.stageScheduleExplanation");
}


function formatConnectorCategory(
  category: string,
  t: (key: string) => string,
) {
  if (category === "mail") return t("controlCenter.categoryMail");
  if (category === "calendar") return t("controlCenter.categoryCalendar");
  return t("controlCenter.categoryCapture");
}

function formatCaptureMode(
  mode: string,
  t: (key: string) => string,
) {
  if (mode === "polling") return t("controlCenter.modePolling");
  return t("controlCenter.modeManual");
}

function formatOutputKind(
  output: string,
  t: (key: string) => string,
) {
  if (output === "canonical_input") return t("controlCenter.outputCanonicalInput");
  if (output === "work_item_draft") return t("controlCenter.outputWorkItemDraft");
  if (output === "confirmed_work_item") return t("controlCenter.outputConfirmedWorkItem");
  return t("controlCenter.outputScheduleBlock");
}

function formatPresetLabel(
  preset: string,
  t: (key: string) => string,
) {
  if (preset === "balanced") return t("settings.options.balanced");
  if (preset === "quality_first") return t("settings.options.qualityFirst");
  if (preset === "manual") return t("settings.options.manual");
  return t("settings.options.localCheap");
}

function formatBackendLabel(
  backend: string,
  t: (key: string) => string,
) {
  if (backend === "ollama") return t("settings.options.backendOllama");
  return t("settings.options.backendMock");
}
