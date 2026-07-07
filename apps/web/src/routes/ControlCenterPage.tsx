import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type ConnectorInstance,
  type GmailOAuthSessionStatus,
  type GoogleCalendarOAuthSessionStatus,
  type HelpTooltipEntry,
} from "../api/client";
import { getApiErrorMessage } from "../api/errors";
import { formatRuleKindLabel } from "../i18n/domainLabels";
import { useI18n } from "../i18n";
import { formatDateTimeForLocale } from "../i18n/format";
import { HelpTooltip } from "../components/help/HelpTooltip";
import { indexTooltipRegistry } from "../help/tooltipRegistry";

const MANUAL_STAGE_FIELDS = [
  { stage: "candidate_detection", key: "models.manual_candidate_detection_model" },
  { stage: "work_item_extraction", key: "models.manual_work_item_extraction_model" },
  { stage: "rule_compiler", key: "models.manual_rule_compiler_model" },
  { stage: "schedule_explanation", key: "models.manual_schedule_explanation_model" },
] as const;

const SOURCE_SETTING_PREFIXES: Record<string, string> = {
  "gmail:personal": "sources.gmail.personal",
  "google_calendar:primary": "sources.google_calendar.primary",
};

type SourceAuthState = {
  status: "disconnected" | "stub_connected" | "oauth_connected";
  accountEmail: string | null;
};

type AvailableCalendarOption = {
  id: string;
  summary: string;
  primary: boolean;
};

export function ControlCenterPage() {
  const { locale, t } = useI18n();
  const [tab, setTab] = useState<"sources" | "rules" | "models">("sources");
  const [selectedInstanceId, setSelectedInstanceId] = useState<string | null>(null);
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
    onMutate: async ({ key, value }) => {
      await queryClient.cancelQueries({ queryKey: ["settings"] });
      const previousSettings = queryClient.getQueryData<
        Array<{ key: string; value_json: unknown; updated_at: string }>
      >(["settings"]);
      queryClient.setQueryData(
        ["settings"],
        (current: Array<{ key: string; value_json: unknown; updated_at: string }> | undefined) => {
          const updatedAt = new Date().toISOString();
          if (!current?.length) {
            return [{ key, value_json: value, updated_at: updatedAt }];
          }
          const exists = current.some((item) => item.key === key);
          if (!exists) {
            return [...current, { key, value_json: value, updated_at: updatedAt }];
          }
          return current.map((item) =>
            item.key === key ? { ...item, value_json: value, updated_at: updatedAt } : item,
          );
        },
      );
      return { previousSettings };
    },
    onError: (_error, _variables, context) => {
      if (context?.previousSettings) {
        queryClient.setQueryData(["settings"], context.previousSettings);
      }
    },
    onSuccess: async (updated) => {
      queryClient.setQueryData(
        ["settings"],
        (current: Array<{ key: string; value_json: unknown; updated_at: string }> | undefined) =>
          current?.map((item) => (item.key === updated.key ? updated : item)) ?? [updated],
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settings"] }),
        queryClient.invalidateQueries({ queryKey: ["models", "status"] }),
      ]);
    },
  });
  const instanceMutation = useMutation({
    mutationFn: ({ id, enabled, polling_interval_min }: { id: string; enabled?: boolean; polling_interval_min?: number }) =>
      api.patchConnectorInstance(id, { enabled, polling_interval_min }),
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
  const authMutation = useMutation({
    mutationFn: ({ connectorId, action }: { connectorId: string; action: "connect" | "disconnect" | "reauth" }) => {
      if (connectorId === "gmail") {
        return action === "disconnect" ? api.disconnectGmail() : api.connectGmail();
      }
      return action === "disconnect" ? api.disconnectGoogleCalendar() : api.connectGoogleCalendar();
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settings"] }),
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
  const sourceInstances = instancesQuery.data ?? [];

  useEffect(() => {
    if (!sourceInstances.length) return;
    if (selectedInstanceId && sourceInstances.some((item) => item.id === selectedInstanceId)) return;
    const preferred =
      sourceInstances.find((item) => item.connector_id === "gmail") ??
      sourceInstances.find((item) => item.connector_id !== "manual") ??
      sourceInstances[0];
    setSelectedInstanceId(preferred.id);
  }, [selectedInstanceId, sourceInstances]);

  const selectedInstance = sourceInstances.find((item) => item.id === selectedInstanceId) ?? sourceInstances[0] ?? null;
  const selectedManifest = manifestsQuery.data?.find((item) => item.connector_id === selectedInstance?.connector_id) ?? null;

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
                const instances = sourceInstances.filter((item) => item.connector_id === connectorId);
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
                    {instances.map((instance) => {
                      const authState = getSourceAuthState(instance.id, settingsMap);
                      return (
                        <div
                          key={instance.id}
                          className={`source-instance ${selectedInstanceId === instance.id ? "selected-source-instance" : ""}`}
                        >
                          <div className="toggle-row">
                            <div className="compact-stack">
                              <strong>{instance.account_label}</strong>
                              <span className="muted-text">{formatAuthState(authState.status, t)}</span>
                              {authState.accountEmail ? <span className="muted-text">{authState.accountEmail}</span> : null}
                              {instance.last_error ? (
                                <span className="error-text">{getApiErrorMessage(instance.last_error, t)}</span>
                              ) : null}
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
                              <span className="muted-text">{t("controlCenter.connectionStatus")}</span>
                              <strong>{formatAuthState(authState.status, t)}</strong>
                            </div>
                          </div>
                          <div className="button-row">
                            <button type="button" className="text-button" onClick={() => setSelectedInstanceId(instance.id)}>
                              {t("controlCenter.manage")}
                            </button>
                            <button type="button" className="text-button" onClick={() => syncMutation.mutate(instance.id)}>
                              {t("actions.syncNow")}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </section>
                );
              })
            : null}
          {selectedInstance && selectedManifest ? (
            <SourceDetailPanel
              instance={selectedInstance}
              manifest={selectedManifest}
              authState={getSourceAuthState(selectedInstance.id, settingsMap)}
              settingsMap={settingsMap}
              tooltips={tooltips}
              onSaveSetting={(key, value) => settingMutation.mutate({ key, value })}
              onSavePolling={(polling_interval_min) =>
                instanceMutation.mutate({ id: selectedInstance.id, polling_interval_min })
              }
              onAuthAction={(action) => authMutation.mutate({ connectorId: selectedInstance.connector_id, action })}
              authPending={authMutation.isPending}
            />
          ) : (
            <section className="panel source-detail-panel">
              <p className="muted-text">{t("controlCenter.noSourceSelected")}</p>
            </section>
          )}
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
                <span className="muted-text">{formatRuleKindLabel(t, rule.rule_kind)}</span>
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
                <span className="muted-text">{formatRuleKindLabel(t, rule.rule_kind)}</span>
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
                <span>{t("settings.labels.activePreset")}</span>
                {tooltips["models.active_preset"] ? (
                  <HelpTooltip
                    title={tooltips["models.active_preset"].title}
                    body={tooltips["models.active_preset"].body}
                  />
                ) : null}
              </div>
              <select
                value={modelPreset}
                onChange={(event) => settingMutation.mutate({ key: "models.active_preset", value: event.target.value })}
              >
                <option value="local_cheap">{t("settings.options.localCheap")}</option>
                <option value="balanced">{t("settings.options.balanced")}</option>
                <option value="quality_first">{t("settings.options.qualityFirst")}</option>
                <option value="manual">{t("settings.options.manual")}</option>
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
              {providerBackend === "ollama"
                ? t("controlCenter.providerNoteOllama")
                : t("controlCenter.providerNoteMock")}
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
            {modelStatusQuery.data?.ollama?.error ? (
              <p className="error-text">{getApiErrorMessage(modelStatusQuery.data.ollama.error, t)}</p>
            ) : null}
            <div className="source-meta">
              <div>
                <span className="muted-text">{t("controlCenter.ollamaModels")}</span>
                <strong>{modelStatusQuery.data?.ollama?.available_models?.join(", ") || "-"}</strong>
              </div>
              <div>
                <span className="muted-text">{t("controlCenter.lastSync")}</span>
                <strong>
                  {modelStatusQuery.data?.ollama?.checked_at
                    ? formatDateTimeForLocale(locale, modelStatusQuery.data.ollama.checked_at)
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

function SourceDetailPanel({
  instance,
  manifest,
  authState,
  settingsMap,
  tooltips,
  onSaveSetting,
  onSavePolling,
  onAuthAction,
  authPending,
}: {
  instance: ConnectorInstance;
  manifest: { connector_id: string; display_name: string };
  authState: SourceAuthState;
  settingsMap: Map<string, unknown>;
  tooltips: Record<string, HelpTooltipEntry>;
  onSaveSetting: (key: string, value: unknown) => void;
  onSavePolling: (polling_interval_min: number) => void;
  onAuthAction: (action: "connect" | "disconnect" | "reauth") => void;
  authPending: boolean;
}) {
  const { locale, t } = useI18n();
  const sourcePrefix = getSourceSettingPrefix(instance.id);
  const rawRetention = Number(settingsMap.get("privacy.raw_snapshot_retention_days") ?? 30);
  const pollingValue = String(instance.polling_interval_min ?? 15);
  const headerTitle = `${manifest.display_name} · ${instance.account_label}`;
  const isGmail = instance.connector_id === "gmail";
  const isGoogleCalendar = instance.connector_id === "google_calendar";
  const availableCalendars = sourcePrefix ? getAvailableCalendars(settingsMap, sourcePrefix) : [];
  const readCalendarIds = sourcePrefix
    ? parseStringList(settingsMap.get(`${sourcePrefix}.read_calendars`))
    : [];
  const defaultWriteCalendar = sourcePrefix
    ? String(settingsMap.get(`${sourcePrefix}.default_write_calendar`) ?? "primary")
    : "primary";
  const readCalendarOptions = mergeCalendarOptions(availableCalendars, readCalendarIds);
  const writeCalendarOptions = mergeCalendarOptions(availableCalendars, [defaultWriteCalendar]);

  return (
    <section className="panel source-detail-panel">
      <div className="section-header">
        <div className="compact-stack detail-header-copy">
          <h3>{headerTitle}</h3>
          <span className="muted-text">{t("controlCenter.sourceDetails")}</span>
        </div>
        <span className={`status-pill ${getAuthStatusPillClass(authState.status)}`}>
          {formatAuthState(authState.status, t)}
        </span>
      </div>
      <div className="source-meta">
        <div>
          <span className="muted-text">{t("controlCenter.connectionStatus")}</span>
          <strong>{formatAuthState(authState.status, t)}</strong>
        </div>
        <div>
          <span className="muted-text">{t("controlCenter.connectedAccount")}</span>
          <strong>{authState.accountEmail ?? "-"}</strong>
        </div>
      </div>
      <div className="button-row detail-toolbar">
        {instance.connector_id === "manual" ? null : isGmail ? (
          authState.status === "disconnected" ? (
            <button
              type="button"
              className="text-button"
              disabled={authPending}
              onClick={() => onAuthAction("connect")}
            >
              {t("controlCenter.connectLocalStub")}
            </button>
          ) : authState.status === "stub_connected" ? (
            <>
              <button
                type="button"
                className="text-button"
                disabled={authPending}
                onClick={() => onAuthAction("reauth")}
              >
                {t("controlCenter.reauthenticate")}
              </button>
              <button
                type="button"
                className="text-button"
                disabled={authPending}
                onClick={() => onAuthAction("disconnect")}
              >
                {t("controlCenter.disconnectSource")}
              </button>
            </>
          ) : (
            <button
              type="button"
              className="text-button"
              disabled={authPending}
              onClick={() => onAuthAction("disconnect")}
            >
              {t("controlCenter.disconnectSource")}
            </button>
          )
        ) : authState.status === "stub_connected" ? (
          <>
            <button
              type="button"
              className="text-button"
              disabled={authPending}
              onClick={() => onAuthAction("reauth")}
            >
              {t("controlCenter.reauthenticate")}
            </button>
            <button
              type="button"
              className="text-button"
              disabled={authPending}
              onClick={() => onAuthAction("disconnect")}
            >
              {t("controlCenter.disconnectSource")}
            </button>
          </>
        ) : authState.status === "oauth_connected" ? (
          <button
            type="button"
            className="text-button"
            disabled={authPending}
            onClick={() => onAuthAction("disconnect")}
          >
            {t("controlCenter.disconnectSource")}
          </button>
        ) : (
          <button
            type="button"
            className="text-button"
            disabled={authPending}
            onClick={() => onAuthAction("connect")}
          >
            {t("controlCenter.connectLocalStub")}
          </button>
        )}
      </div>
      <p className="muted-text detail-note">
        {instance.connector_id === "manual"
          ? t("controlCenter.manualSourceNote")
          : authState.status === "oauth_connected"
            ? isGoogleCalendar
              ? t("controlCenter.liveCalendarOauthConnectedNote")
              : t("controlCenter.liveOauthConnectedNote")
            : authState.status === "stub_connected"
              ? t("controlCenter.localStubConnectedNote")
              : t("controlCenter.localStubDisconnectedNote")}
      </p>
      {instance.last_error ? <p className="error-text">{getApiErrorMessage(instance.last_error, t)}</p> : null}
      {isGmail && sourcePrefix ? (
        <GmailOAuthPanel
          sourcePrefix={sourcePrefix}
          settingsMap={settingsMap}
          authState={authState}
        />
      ) : null}
      {isGoogleCalendar && sourcePrefix ? (
        <GoogleCalendarOAuthPanel
          sourcePrefix={sourcePrefix}
          settingsMap={settingsMap}
          authState={authState}
        />
      ) : null}
      <SourceTextSettingRow
        label={t("controlCenter.pollingInterval")}
        settingKey={`${instance.id}.polling_interval_min`}
        value={pollingValue}
        inputType="number"
        onSave={(value) => onSavePolling(Number(value))}
      />
      {isGmail && sourcePrefix ? (
        <>
          <SourceTextSettingRow
            label={t("controlCenter.includeLabels")}
            settingKey={`${sourcePrefix}.include_labels`}
            value={stringifyStringList(settingsMap.get(`${sourcePrefix}.include_labels`))}
            tooltip={tooltips[`${sourcePrefix}.include_labels`]}
            onSave={(value) => onSaveSetting(`${sourcePrefix}.include_labels`, parseCommaSeparatedList(value))}
          />
          <SourceTextSettingRow
            label={t("controlCenter.excludeLabels")}
            settingKey={`${sourcePrefix}.exclude_labels`}
            value={stringifyStringList(settingsMap.get(`${sourcePrefix}.exclude_labels`))}
            tooltip={tooltips[`${sourcePrefix}.exclude_labels`]}
            onSave={(value) => onSaveSetting(`${sourcePrefix}.exclude_labels`, parseCommaSeparatedList(value))}
          />
          <SourceToggleSettingRow
            label={t("controlCenter.fetchThreadContext")}
            settingKey={`${sourcePrefix}.fetch_thread_context`}
            checked={Boolean(settingsMap.get(`${sourcePrefix}.fetch_thread_context`) ?? true)}
            tooltip={tooltips[`${sourcePrefix}.fetch_thread_context`]}
            onToggle={(checked) => onSaveSetting(`${sourcePrefix}.fetch_thread_context`, checked)}
          />
          <SourceToggleSettingRow
            label={t("controlCenter.sourceAutoDrafts")}
            settingKey={`${sourcePrefix}.auto_generate_drafts`}
            checked={Boolean(settingsMap.get(`${sourcePrefix}.auto_generate_drafts`) ?? true)}
            tooltip={tooltips[`${sourcePrefix}.auto_generate_drafts`]}
            onToggle={(checked) => onSaveSetting(`${sourcePrefix}.auto_generate_drafts`, checked)}
          />
          <SourceTextSettingRow
            label={t("settings.labels.rawSnapshotRetentionDays")}
            settingKey="privacy.raw_snapshot_retention_days"
            value={String(rawRetention)}
            inputType="number"
            tooltip={tooltips["privacy.raw_snapshot_retention_days"]}
            onSave={(value) => onSaveSetting("privacy.raw_snapshot_retention_days", Number(value))}
          />
        </>
      ) : null}
      {isGoogleCalendar && sourcePrefix ? (
        <>
          {readCalendarOptions.length ? (
            <SourceChecklistSettingRow
              label={t("controlCenter.readCalendars")}
              settingKey={`${sourcePrefix}.read_calendars`}
              options={readCalendarOptions}
              selectedIds={readCalendarIds}
              tooltip={tooltips[`${sourcePrefix}.read_calendars`]}
              onToggle={(calendarId, checked) => {
                const nextIds = new Set(readCalendarIds);
                if (checked) {
                  nextIds.add(calendarId);
                } else {
                  nextIds.delete(calendarId);
                }
                onSaveSetting(`${sourcePrefix}.read_calendars`, Array.from(nextIds));
              }}
            />
          ) : (
            <SourceTextSettingRow
              label={t("controlCenter.readCalendars")}
              settingKey={`${sourcePrefix}.read_calendars`}
              value={stringifyStringList(settingsMap.get(`${sourcePrefix}.read_calendars`))}
              tooltip={tooltips[`${sourcePrefix}.read_calendars`]}
              onSave={(value) => onSaveSetting(`${sourcePrefix}.read_calendars`, parseCommaSeparatedList(value))}
            />
          )}
          {writeCalendarOptions.length ? (
            <SourceSelectSettingRow
              label={t("controlCenter.defaultWriteCalendar")}
              settingKey={`${sourcePrefix}.default_write_calendar`}
              value={defaultWriteCalendar}
              tooltip={tooltips[`${sourcePrefix}.default_write_calendar`]}
              options={writeCalendarOptions}
              onSave={(value) => onSaveSetting(`${sourcePrefix}.default_write_calendar`, value)}
            />
          ) : (
            <SourceTextSettingRow
              label={t("controlCenter.defaultWriteCalendar")}
              settingKey={`${sourcePrefix}.default_write_calendar`}
              value={defaultWriteCalendar}
              tooltip={tooltips[`${sourcePrefix}.default_write_calendar`]}
              onSave={(value) => onSaveSetting(`${sourcePrefix}.default_write_calendar`, value)}
            />
          )}
          <SourceToggleSettingRow
            label={t("settings.labels.autoImportCalendarItems")}
            settingKey="calendar.auto_import_calendar_items"
            checked={Boolean(settingsMap.get("calendar.auto_import_calendar_items") ?? true)}
            tooltip={tooltips["calendar.auto_import_calendar_items"]}
            onToggle={(checked) => onSaveSetting("calendar.auto_import_calendar_items", checked)}
          />
          <SourceToggleSettingRow
            label={t("settings.labels.askBeforeCalendarPublish")}
            settingKey="automation.ask_before_calendar_publish"
            checked={Boolean(settingsMap.get("automation.ask_before_calendar_publish") ?? true)}
            tooltip={tooltips["automation.ask_before_calendar_publish"]}
            onToggle={(checked) => onSaveSetting("automation.ask_before_calendar_publish", checked)}
          />
        </>
      ) : null}
    </section>
  );
}

function GmailOAuthPanel({
  sourcePrefix,
  settingsMap,
  authState,
}: {
  sourcePrefix: string;
  settingsMap: Map<string, unknown>;
  authState: SourceAuthState;
}) {
  const { locale, t } = useI18n();
  const queryClient = useQueryClient();
  const [clientId, setClientId] = useState(
    String(settingsMap.get(`${sourcePrefix}.oauth_client_id`) ?? ""),
  );
  const [clientSecret, setClientSecret] = useState("");
  const [loginHint, setLoginHint] = useState(authState.accountEmail ?? "");
  const [sessionSnapshot, setSessionSnapshot] = useState<GmailOAuthSessionStatus | null>(null);

  useEffect(() => {
    setClientId(String(settingsMap.get(`${sourcePrefix}.oauth_client_id`) ?? ""));
  }, [settingsMap, sourcePrefix]);

  useEffect(() => {
    setLoginHint((current) => current || authState.accountEmail || "");
  }, [authState.accountEmail]);

  const startMutation = useMutation({
    mutationFn: () =>
      api.startGmailOAuth({
        client_id: clientId.trim(),
        client_secret: clientSecret.trim() || undefined,
        login_hint: loginHint.trim() || undefined,
      }),
    onSuccess: async (payload) => {
      setClientSecret("");
      setSessionSnapshot({
        auth_session_id: payload.auth_session_id,
        status: "pending_user",
        authorize_url: payload.authorize_url,
        redirect_uri: payload.redirect_uri,
        expires_at: payload.expires_at,
        account_email: null,
        error_message: null,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settings"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
  });

  const sessionStatusQuery = useQuery({
    queryKey: ["connectors", "gmail", "oauth-session", sessionSnapshot?.auth_session_id],
    queryFn: () => api.getGmailOAuthSession(sessionSnapshot!.auth_session_id),
    enabled: Boolean(sessionSnapshot?.auth_session_id),
    refetchInterval: (query) =>
      query.state.data?.status === "pending_user" || !query.state.data ? 2000 : false,
  });

  useEffect(() => {
    if (sessionStatusQuery.data?.status !== "connected") return;
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ["settings"] }),
      queryClient.invalidateQueries({ queryKey: ["connectors", "instances"] }),
      queryClient.invalidateQueries({ queryKey: ["connectors", "status"] }),
      queryClient.invalidateQueries({ queryKey: ["logs"] }),
    ]);
  }, [queryClient, sessionStatusQuery.data?.status]);

  const session = sessionStatusQuery.data ?? sessionSnapshot;
  const sessionError = startMutation.error ? getApiErrorMessage(startMutation.error, t) : null;

  return (
    <div className="settings-action-card gmail-oauth-card">
      <div className="source-header">
        <div className="compact-stack">
          <strong>{t("controlCenter.gmailLiveOAuth")}</strong>
          <span className="muted-text">
            {authState.status === "oauth_connected"
              ? t("controlCenter.oauthConnectedHelp")
              : t("controlCenter.oauthSetupHelp")}
          </span>
        </div>
        <span className={`status-pill ${getOauthSessionPillClass(session?.status)}`}>
          {formatOauthSessionStatus(session?.status, t)}
        </span>
      </div>
      <div className="gmail-oauth-grid">
        <label className="field">
          <span>{t("controlCenter.oauthClientId")}</span>
          <input
            aria-label={t("controlCenter.oauthClientId")}
            value={clientId}
            onChange={(event) => setClientId(event.target.value)}
          />
        </label>
        <label className="field">
          <span>{t("controlCenter.oauthClientSecret")}</span>
          <input
            aria-label={t("controlCenter.oauthClientSecret")}
            type="password"
            value={clientSecret}
            onChange={(event) => setClientSecret(event.target.value)}
          />
        </label>
        <label className="field gmail-oauth-login-hint">
          <span>{t("controlCenter.oauthLoginHint")}</span>
          <input
            aria-label={t("controlCenter.oauthLoginHint")}
            value={loginHint}
            onChange={(event) => setLoginHint(event.target.value)}
          />
        </label>
      </div>
      {sessionError ? <p className="error-text">{sessionError}</p> : null}
      {session?.error_message ? <p className="error-text">{getApiErrorMessage(session.error_message, t)}</p> : null}
      <div className="button-row">
        <button
          type="button"
          className="primary-button"
          disabled={startMutation.isPending || !clientId.trim()}
          onClick={() => startMutation.mutate()}
        >
          {t("controlCenter.startOauth")}
        </button>
        {session ? (
          <a
            className="text-button gmail-oauth-link"
            href={session.authorize_url}
            rel="noreferrer"
            target="_blank"
          >
            {t("controlCenter.openGoogleSignIn")}
          </a>
        ) : null}
        {session ? (
          <button
            type="button"
            className="text-button"
            disabled={sessionStatusQuery.isFetching}
            onClick={() => sessionStatusQuery.refetch()}
          >
            {t("controlCenter.checkOauthStatus")}
          </button>
        ) : null}
      </div>
      {session ? (
        <div className="gmail-oauth-meta">
          <div>
            <span className="muted-text">{t("controlCenter.oauthRedirectUri")}</span>
            <strong>{session.redirect_uri}</strong>
          </div>
          <div>
            <span className="muted-text">{t("controlCenter.oauthExpiresAt")}</span>
            <strong>{formatDateTimeForLocale(locale, session.expires_at)}</strong>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function GoogleCalendarOAuthPanel({
  sourcePrefix,
  settingsMap,
  authState,
}: {
  sourcePrefix: string;
  settingsMap: Map<string, unknown>;
  authState: SourceAuthState;
}) {
  const { locale, t } = useI18n();
  const queryClient = useQueryClient();
  const [clientId, setClientId] = useState(
    String(settingsMap.get(`${sourcePrefix}.oauth_client_id`) ?? ""),
  );
  const [clientSecret, setClientSecret] = useState("");
  const [loginHint, setLoginHint] = useState(authState.accountEmail ?? "");
  const [sessionSnapshot, setSessionSnapshot] = useState<GoogleCalendarOAuthSessionStatus | null>(
    null,
  );

  useEffect(() => {
    setClientId(String(settingsMap.get(`${sourcePrefix}.oauth_client_id`) ?? ""));
  }, [settingsMap, sourcePrefix]);

  useEffect(() => {
    setLoginHint((current) => current || authState.accountEmail || "");
  }, [authState.accountEmail]);

  const availableCalendars = useMemo(
    () => getAvailableCalendars(settingsMap, sourcePrefix),
    [settingsMap, sourcePrefix],
  );

  const startMutation = useMutation({
    mutationFn: () =>
      api.startGoogleCalendarOAuth({
        client_id: clientId.trim(),
        client_secret: clientSecret.trim() || undefined,
        login_hint: loginHint.trim() || undefined,
      }),
    onSuccess: async (payload) => {
      setClientSecret("");
      setSessionSnapshot({
        auth_session_id: payload.auth_session_id,
        status: "pending_user",
        authorize_url: payload.authorize_url,
        redirect_uri: payload.redirect_uri,
        expires_at: payload.expires_at,
        account_email: null,
        error_message: null,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["settings"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
  });

  const sessionStatusQuery = useQuery({
    queryKey: ["connectors", "google-calendar", "oauth-session", sessionSnapshot?.auth_session_id],
    queryFn: () => api.getGoogleCalendarOAuthSession(sessionSnapshot!.auth_session_id),
    enabled: Boolean(sessionSnapshot?.auth_session_id),
    refetchInterval: (query) =>
      query.state.data?.status === "pending_user" || !query.state.data ? 2000 : false,
  });

  useEffect(() => {
    if (sessionStatusQuery.data?.status !== "connected") return;
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ["settings"] }),
      queryClient.invalidateQueries({ queryKey: ["connectors", "instances"] }),
      queryClient.invalidateQueries({ queryKey: ["connectors", "status"] }),
      queryClient.invalidateQueries({ queryKey: ["logs"] }),
    ]);
  }, [queryClient, sessionStatusQuery.data?.status]);

  const session = sessionStatusQuery.data ?? sessionSnapshot;
  const sessionError = startMutation.error ? getApiErrorMessage(startMutation.error, t) : null;

  return (
    <div className="settings-action-card gmail-oauth-card google-calendar-oauth-card">
      <div className="source-header">
        <div className="compact-stack">
          <strong>{t("controlCenter.googleCalendarLiveOAuth")}</strong>
          <span className="muted-text">
            {authState.status === "oauth_connected"
              ? t("controlCenter.calendarOauthConnectedHelp")
              : t("controlCenter.calendarOauthSetupHelp")}
          </span>
        </div>
        <span className={`status-pill ${getOauthSessionPillClass(session?.status)}`}>
          {formatGoogleCalendarOauthSessionStatus(session?.status, t)}
        </span>
      </div>
      <div className="gmail-oauth-grid">
        <label className="field">
          <span>{t("controlCenter.oauthClientId")}</span>
          <input
            aria-label={t("controlCenter.oauthClientId")}
            value={clientId}
            onChange={(event) => setClientId(event.target.value)}
          />
        </label>
        <label className="field">
          <span>{t("controlCenter.oauthClientSecret")}</span>
          <input
            aria-label={t("controlCenter.oauthClientSecret")}
            type="password"
            value={clientSecret}
            onChange={(event) => setClientSecret(event.target.value)}
          />
        </label>
        <label className="field gmail-oauth-login-hint">
          <span>{t("controlCenter.oauthLoginHint")}</span>
          <input
            aria-label={t("controlCenter.oauthLoginHint")}
            value={loginHint}
            onChange={(event) => setLoginHint(event.target.value)}
          />
        </label>
      </div>
      {sessionError ? <p className="error-text">{sessionError}</p> : null}
      {session?.error_message ? <p className="error-text">{getApiErrorMessage(session.error_message, t)}</p> : null}
      <div className="button-row">
        <button
          type="button"
          className="primary-button"
          disabled={startMutation.isPending || !clientId.trim()}
          onClick={() => startMutation.mutate()}
        >
          {t("controlCenter.startOauth")}
        </button>
        {session ? (
          <a
            className="text-button gmail-oauth-link"
            href={session.authorize_url}
            rel="noreferrer"
            target="_blank"
          >
            {t("controlCenter.openGoogleSignIn")}
          </a>
        ) : null}
        {session ? (
          <button
            type="button"
            className="text-button"
            disabled={sessionStatusQuery.isFetching}
            onClick={() => sessionStatusQuery.refetch()}
          >
            {t("controlCenter.checkOauthStatus")}
          </button>
        ) : null}
      </div>
      {session ? (
        <div className="gmail-oauth-meta">
          <div>
            <span className="muted-text">{t("controlCenter.oauthRedirectUri")}</span>
            <strong>{session.redirect_uri}</strong>
          </div>
          <div>
            <span className="muted-text">{t("controlCenter.oauthExpiresAt")}</span>
            <strong>{formatDateTimeForLocale(locale, session.expires_at)}</strong>
          </div>
        </div>
      ) : null}
      {availableCalendars.length ? (
        <div className="gmail-oauth-meta">
          <div>
            <span className="muted-text">{t("controlCenter.availableCalendars")}</span>
            <div className="inline-tags oauth-calendar-tags">
              {availableCalendars.map((calendar) => (
                <span key={calendar.id} className="badge badge-muted oauth-calendar-badge">
                  {formatCalendarOptionLabel(calendar)}
                </span>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function SourceTextSettingRow({
  label,
  settingKey,
  value,
  tooltip,
  inputType = "text",
  onSave,
}: {
  label: string;
  settingKey: string;
  value: string;
  tooltip?: HelpTooltipEntry;
  inputType?: "text" | "number";
  onSave: (value: string) => void;
}) {
  const { t } = useI18n();
  const [draft, setDraft] = useState(value);

  useEffect(() => {
    setDraft(value);
  }, [value]);

  return (
    <div className="setting-row source-detail-row">
      <div className="setting-heading">
        <div className="setting-label">
          <span>{label}</span>
          {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
        </div>
        <span className="setting-key">{settingKey}</span>
      </div>
      <div className="setting-action-stack">
        <div className="setting-action-row">
          <input aria-label={label} type={inputType} value={draft} onChange={(event) => setDraft(event.target.value)} />
          <button type="button" className="text-button" onClick={() => onSave(draft)}>
            {t("actions.save")}
          </button>
        </div>
      </div>
    </div>
  );
}

function SourceToggleSettingRow({
  label,
  settingKey,
  checked,
  tooltip,
  onToggle,
}: {
  label: string;
  settingKey: string;
  checked: boolean;
  tooltip?: HelpTooltipEntry;
  onToggle: (checked: boolean) => void;
}) {
  const { t } = useI18n();
  return (
    <div className="setting-row source-detail-row">
      <div className="setting-heading">
        <div className="setting-label">
          <span>{label}</span>
          {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
        </div>
        <span className="setting-key">{settingKey}</span>
      </div>
      <label className="setting-toggle">
        <span className="muted-text">{checked ? t("settings.enabled") : t("settings.disabled")}</span>
        <input aria-label={label} type="checkbox" checked={checked} onChange={(event) => onToggle(event.target.checked)} />
      </label>
    </div>
  );
}

function SourceSelectSettingRow({
  label,
  settingKey,
  value,
  options,
  tooltip,
  onSave,
}: {
  label: string;
  settingKey: string;
  value: string;
  options: AvailableCalendarOption[];
  tooltip?: HelpTooltipEntry;
  onSave: (value: string) => void;
}) {
  return (
    <div className="setting-row source-detail-row">
      <div className="setting-heading">
        <div className="setting-label">
          <span>{label}</span>
          {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
        </div>
        <span className="setting-key">{settingKey}</span>
      </div>
      <label className="field calendar-select-label">
        <select aria-label={label} value={value} onChange={(event) => onSave(event.target.value)}>
          {options.map((option) => (
            <option key={option.id} value={option.id}>
              {formatCalendarOptionLabel(option)}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function SourceChecklistSettingRow({
  label,
  settingKey,
  options,
  selectedIds,
  tooltip,
  onToggle,
}: {
  label: string;
  settingKey: string;
  options: AvailableCalendarOption[];
  selectedIds: string[];
  tooltip?: HelpTooltipEntry;
  onToggle: (calendarId: string, checked: boolean) => void;
}) {
  const selectedKey = selectedIds.join("\u0000");
  const [draftSelectedIds, setDraftSelectedIds] = useState(selectedIds);

  useEffect(() => {
    setDraftSelectedIds(selectedIds);
  }, [selectedKey]);

  return (
    <div className="setting-row source-detail-row">
      <div className="setting-heading">
        <div className="setting-label">
          <span>{label}</span>
          {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
        </div>
        <span className="setting-key">{settingKey}</span>
      </div>
      <div className="setting-action-stack calendar-choice-list">
        {options.map((option) => {
          const optionLabel = formatCalendarOptionLabel(option);
          const checked = draftSelectedIds.includes(option.id);
          return (
            <label key={option.id} className="calendar-choice-item">
              <div className="calendar-choice-copy">
                <strong>{option.summary}</strong>
                {option.summary !== option.id ? <span className="muted-text">{option.id}</span> : null}
              </div>
              <input
                aria-label={optionLabel}
                type="checkbox"
                checked={checked}
                onChange={(event) => {
                  const nextSelectedIds = event.target.checked
                    ? [...draftSelectedIds.filter((item) => item !== option.id), option.id]
                    : draftSelectedIds.filter((item) => item !== option.id);
                  setDraftSelectedIds(nextSelectedIds);
                  onToggle(option.id, event.target.checked);
                }}
              />
            </label>
          );
        })}
      </div>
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

function getSourceSettingPrefix(instanceId: string): string | null {
  return SOURCE_SETTING_PREFIXES[instanceId] ?? null;
}

function getSourceAuthState(instanceId: string, settingsMap: Map<string, unknown>): SourceAuthState {
  const prefix = getSourceSettingPrefix(instanceId);
  if (!prefix) {
    return { status: "disconnected", accountEmail: null };
  }
  const status = String(settingsMap.get(`${prefix}.auth_state`) ?? "disconnected");
  const accountEmail = String(settingsMap.get(`${prefix}.account_email`) ?? "").trim();
  return {
    status:
      status === "oauth_connected"
        ? "oauth_connected"
        : status === "stub_connected"
          ? "stub_connected"
          : "disconnected",
    accountEmail: accountEmail || null,
  };
}

function stringifyStringList(value: unknown): string {
  return Array.isArray(value) ? value.join(", ") : "";
}

function parseStringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value
        .map((item) => String(item).trim())
        .filter(Boolean)
    : [];
}

function parseCommaSeparatedList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function getAvailableCalendars(
  settingsMap: Map<string, unknown>,
  sourcePrefix: string,
): AvailableCalendarOption[] {
  const raw = settingsMap.get(`${sourcePrefix}.available_calendars`);
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(
      (item): item is Record<string, unknown> =>
        Boolean(item) && typeof item === "object",
    )
    .map((item) => ({
      id: String(item.id ?? ""),
      summary: String(item.summary ?? item.id ?? ""),
      primary: Boolean(item.primary),
    }))
    .filter((item) => item.id);
}

function mergeCalendarOptions(
  calendars: AvailableCalendarOption[],
  selectedIds: string[],
): AvailableCalendarOption[] {
  const seenIds = new Set(calendars.map((calendar) => calendar.id));
  const extras = selectedIds
    .map((calendarId) => calendarId.trim())
    .filter((calendarId) => calendarId && !seenIds.has(calendarId))
    .map((calendarId) => ({
      id: calendarId,
      summary: calendarId,
      primary: calendarId === "primary",
    }));
  return [...calendars, ...extras];
}

function formatCalendarOptionLabel(calendar: AvailableCalendarOption): string {
  if (calendar.primary) {
    return calendar.summary === calendar.id
      ? `${calendar.summary} (primary)`
      : `${calendar.summary} (${calendar.id}, primary)`;
  }
  return calendar.summary === calendar.id ? calendar.summary : `${calendar.summary} (${calendar.id})`;
}

function formatStatus(
  status: string,
  t: (key: string) => string,
) {
  if (status === "enabled") return t("controlCenter.statusEnabled");
  if (status === "error") return t("controlCenter.statusError");
  return t("controlCenter.statusDisabled");
}

function formatAuthState(
  status: "disconnected" | "stub_connected" | "oauth_connected",
  t: (key: string) => string,
) {
  if (status === "oauth_connected") return t("controlCenter.authOauthConnected");
  if (status === "stub_connected") return t("controlCenter.authStubConnected");
  return t("controlCenter.authDisconnected");
}

function getAuthStatusPillClass(status: SourceAuthState["status"]) {
  if (status === "oauth_connected" || status === "stub_connected") return "status-enabled";
  return "status-disabled";
}

function formatOauthSessionStatus(
  status: GmailOAuthSessionStatus["status"] | undefined,
  t: (key: string) => string,
) {
  if (status === "connected") return t("controlCenter.oauthStatusConnected");
  if (status === "error") return t("controlCenter.oauthStatusError");
  return t("controlCenter.oauthStatusPending");
}

function formatGoogleCalendarOauthSessionStatus(
  status: GoogleCalendarOAuthSessionStatus["status"] | undefined,
  t: (key: string) => string,
) {
  if (status === "connected") return t("controlCenter.oauthStatusConnected");
  if (status === "error") return t("controlCenter.oauthStatusError");
  return t("controlCenter.oauthStatusPending");
}

function getOauthSessionPillClass(status: GmailOAuthSessionStatus["status"] | undefined) {
  if (status === "connected") return "status-enabled";
  if (status === "error") return "status-error";
  return "status-disabled";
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
