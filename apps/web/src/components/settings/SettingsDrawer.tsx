import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type DataExportBundle, type HelpTooltipEntry, type LocalBackupRecord } from "../../api/client";
import { useI18n } from "../../i18n";
import { formatDateTimeForLocale } from "../../i18n/format";
import { HelpTooltip } from "../help/HelpTooltip";
import { indexTooltipRegistry } from "../../help/tooltipRegistry";
import {
  SETTING_PRESENTATIONS,
  SETTINGS_SECTIONS,
  type SettingControlKind,
  type SettingPresentation,
} from "./settingCatalog";

type SettingItem = {
  key: string;
  value_json: unknown;
  updated_at: string;
};

type Translator = (key: string) => string;
type SyncNotice = {
  tone: "info" | "error";
  message: string;
};

export function SettingsDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { locale, t, setLocale } = useI18n();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [syncNotice, setSyncNotice] = useState<SyncNotice | null>(null);
  const [loadedImportBundle, setLoadedImportBundle] = useState<DataExportBundle | null>(null);
  const [loadedImportName, setLoadedImportName] = useState("");
  const [loadedImportError, setLoadedImportError] = useState("");
  const query = useQuery({
    queryKey: ["settings"],
    queryFn: api.getSettings,
    enabled: open,
  });
  const metaQuery = useQuery({
    queryKey: ["settings", "meta"],
    queryFn: api.getSettingsMeta,
    enabled: open,
  });
  const helpQuery = useQuery({
    queryKey: ["help", "tooltips"],
    queryFn: api.getHelpTooltips,
    enabled: open,
  });
  const backupsQuery = useQuery({
    queryKey: ["data", "backups"],
    queryFn: api.listLocalBackups,
    enabled: open,
  });
  const mutation = useMutation({
    mutationFn: ({ key, value }: { key: string; value: unknown }) => api.patchSetting(key, value),
    onSuccess: (updated) => {
      queryClient.setQueryData(
        ["settings"],
        (current: Array<{ key: string; value_json: unknown; updated_at: string }> | undefined) =>
          current?.map((item) => (item.key === updated.key ? updated : item)) ?? [updated],
        );
    },
  });
  const exportMutation = useMutation({
    mutationFn: api.exportDataBundle,
    onSuccess: (bundle) => {
      downloadJsonFile(
        `taskos-export-${bundle.exported_at.replaceAll(":", "-")}.json`,
        bundle,
      );
      setSyncNotice({ tone: "info", message: t("settings.exportReady") });
    },
    onError: (error) => {
      setSyncNotice({
        tone: "error",
        message: error instanceof Error ? error.message : t("settings.exportFailed"),
      });
    },
  });
  const createBackupMutation = useMutation({
    mutationFn: api.createLocalBackup,
    onSuccess: async () => {
      setSyncNotice({ tone: "info", message: t("settings.backupCreated") });
      await backupsQuery.refetch();
    },
    onError: (error) => {
      setSyncNotice({
        tone: "error",
        message: error instanceof Error ? error.message : t("settings.backupFailed"),
      });
    },
  });
  const importMutation = useMutation({
    mutationFn: (bundle: DataExportBundle) => api.importDataBundle(bundle),
    onSuccess: async (_, bundle) => {
      await queryClient.invalidateQueries();
      setLoadedImportBundle(null);
      setLoadedImportName("");
      setLoadedImportError("");
      setSyncNotice({ tone: "info", message: t("settings.importComplete") });
      setLocale(extractBundleLocale(bundle));
      await backupsQuery.refetch();
    },
    onError: (error) => {
      setSyncNotice({
        tone: "error",
        message: error instanceof Error ? error.message : t("settings.importFailed"),
      });
    },
  });
  const restoreBackupMutation = useMutation({
    mutationFn: (backupId: string) => api.restoreLocalBackup(backupId),
    onSuccess: async () => {
      await queryClient.invalidateQueries();
      const refreshedSettings = await api.getSettings();
      const localeValue = refreshedSettings.find((item) => item.key === "language.ui_language")?.value_json;
      setLocale(localeValue === "en-US" ? "en-US" : "zh-CN");
      setSyncNotice({ tone: "info", message: t("settings.restoreComplete") });
      await backupsQuery.refetch();
    },
    onError: (error) => {
      setSyncNotice({
        tone: "error",
        message: error instanceof Error ? error.message : t("settings.restoreFailed"),
      });
    },
  });

  const tooltips = useMemo(() => indexTooltipRegistry(helpQuery.data ?? []), [helpQuery.data]);
  const settings = query.data ?? [];
  const settingsMap = useMemo(() => new Map(settings.map((item) => [item.key, item])), [settings]);
  const modelPreset = String(settingsMap.get("models.active_preset")?.value_json ?? "local_cheap");
  const providerBackend = String(settingsMap.get("models.provider_backend")?.value_json ?? "mock");

  const visibleState = useMemo(() => {
    const needle = search.trim().toLowerCase();

    const matchesSearch = (key: string, extras: string[] = []) => {
      if (!needle) return true;
      const tooltip = tooltips[key];
      const presentation = SETTING_PRESENTATIONS[key];
      const values = [
        key,
        presentation ? t(presentation.labelKey) : key,
        ...(presentation?.searchTerms ?? []),
        ...extras,
        tooltip?.title["zh-CN"],
        tooltip?.title["en-US"],
        tooltip?.body["zh-CN"],
        tooltip?.body["en-US"],
      ].filter(Boolean);
      return values.some((value) => String(value).toLowerCase().includes(needle));
    };

    const isContextuallyVisible = (key: string) => {
      if (!needle && key.startsWith("models.manual_") && modelPreset !== "manual") {
        return false;
      }
      if (!needle && key === "models.ollama_base_url" && providerBackend !== "ollama") {
        return false;
      }
      return true;
    };

    const sections = SETTINGS_SECTIONS.map((section) => {
      const items = section.keys
        .map((key) => settingsMap.get(key))
        .filter((item): item is SettingItem => Boolean(item))
        .filter((item) => isContextuallyVisible(item.key))
        .filter((item) => matchesSearch(item.key));
      return { ...section, items };
    }).filter((section) => section.items.length > 0);

    const showVaultPath = matchesSearch("system.vault_path", [
      t("settings.vaultPath"),
      metaQuery.data?.vault_path ?? "",
      metaQuery.data?.db_path ?? "",
    ]);

    return {
      sections,
      showVaultPath,
      hasResults: showVaultPath || sections.length > 0,
    };
  }, [metaQuery.data, modelPreset, providerBackend, search, settingsMap, t, tooltips]);

  if (!open) return null;

  return (
    <div className="drawer drawer-right drawer-settings">
      <div className="section-header">
        <div>
          <h3>{t("settings.title")}</h3>
          <p className="drawer-subtitle">{t("settings.subtitle")}</p>
        </div>
        <button type="button" className="text-button" onClick={onClose}>
          {t("actions.cancel")}
        </button>
      </div>
      <label className="field">
        <span>{t("settings.search")}</span>
        <input
          placeholder={t("settings.searchPlaceholder")}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      {query.isPending ? <p className="muted-text">{t("settings.loading")}</p> : null}
      {visibleState.sections.map((section) => (
        <section key={section.id} className="stack settings-section">
          <h4>{t(section.titleKey)}</h4>
          {section.id === "dataSync" && visibleState.showVaultPath && metaQuery.data ? (
            <div className="setting-row">
              <div className="setting-heading">
                <div className="setting-label">
                  <span>{t("settings.vaultPath")}</span>
                </div>
                <span className="setting-key">system.vault_path</span>
              </div>
              <div className="setting-action-stack">
                <input value={metaQuery.data.vault_path} readOnly />
                <small className="muted-text">{metaQuery.data.db_path}</small>
              </div>
            </div>
          ) : null}
          {section.id === "dataSync" ? (
            <DataSyncPanel
              t={t}
              notice={syncNotice}
              loadedImportBundle={loadedImportBundle}
              loadedImportName={loadedImportName}
              loadedImportError={loadedImportError}
              backups={backupsQuery.data ?? []}
              locale={locale}
              loadingBackups={backupsQuery.isPending}
              busy={
                exportMutation.isPending ||
                createBackupMutation.isPending ||
                importMutation.isPending ||
                restoreBackupMutation.isPending
              }
              onExport={() => exportMutation.mutate()}
              onCreateBackup={() => createBackupMutation.mutate()}
              onImportFile={async (file) => {
                try {
                  const raw = await file.text();
                  setLoadedImportBundle(JSON.parse(raw) as DataExportBundle);
                  setLoadedImportName(file.name);
                  setLoadedImportError("");
                  setSyncNotice(null);
                } catch (error) {
                  setLoadedImportBundle(null);
                  setLoadedImportName("");
                  setLoadedImportError(
                    error instanceof Error ? error.message : t("settings.importFailed"),
                  );
                }
              }}
              onImportLoaded={() => {
                if (!loadedImportBundle) {
                  setLoadedImportError(t("settings.noImportLoaded"));
                  return;
                }
                setLoadedImportError("");
                importMutation.mutate(loadedImportBundle);
              }}
              onRestore={(backupId) => restoreBackupMutation.mutate(backupId)}
            />
          ) : null}
          {section.items.map((item) => (
            <SettingRow
              key={item.key}
              item={item}
              tooltip={tooltips[item.key]}
              presentation={SETTING_PRESENTATIONS[item.key]}
              showKey={search.trim().length > 0}
              t={t}
              onCommit={(value) => {
                if (item.key === "language.ui_language" && typeof value === "string") {
                  setLocale(value as "zh-CN" | "en-US");
                }
                mutation.mutate({ key: item.key, value });
              }}
            />
          ))}
        </section>
      ))}
      {!query.isPending && !visibleState.hasResults ? <p>{t("settings.noResults")}</p> : null}
    </div>
  );
}

function DataSyncPanel({
  t,
  locale,
  notice,
  loadedImportBundle,
  loadedImportName,
  loadedImportError,
  backups,
  loadingBackups,
  busy,
  onExport,
  onCreateBackup,
  onImportFile,
  onImportLoaded,
  onRestore,
}: {
  t: Translator;
  locale: "zh-CN" | "en-US";
  notice: SyncNotice | null;
  loadedImportBundle: DataExportBundle | null;
  loadedImportName: string;
  loadedImportError: string;
  backups: LocalBackupRecord[];
  loadingBackups: boolean;
  busy: boolean;
  onExport: () => void;
  onCreateBackup: () => void;
  onImportFile: (file: File) => Promise<void>;
  onImportLoaded: () => void;
  onRestore: (backupId: string) => void;
}) {
  return (
    <section className="settings-action-card stack">
      <p className="muted-text">{t("settings.dataSyncNote")}</p>
      <div className="button-row">
        <button type="button" className="primary-button" disabled={busy} onClick={onExport}>
          {t("settings.exportSnapshot")}
        </button>
        <button type="button" className="text-button" disabled={busy} onClick={onCreateBackup}>
          {t("settings.createBackup")}
        </button>
      </div>
      <div className="stack">
        <label className="field">
          <span>{t("settings.loadImportFile")}</span>
          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (!file) {
                return;
              }
              void onImportFile(file);
              event.target.value = "";
            }}
          />
        </label>
        {loadedImportName ? (
          <div className="setting-action-row">
            <div className="compact-stack settings-import-summary">
              <strong>{loadedImportName}</strong>
              <span className="muted-text">{t("settings.importLoaded")}</span>
            </div>
            <button type="button" className="text-button" disabled={busy} onClick={onImportLoaded}>
              {t("settings.importSnapshot")}
            </button>
          </div>
        ) : null}
        {loadedImportBundle?.counts ? (
          <SnapshotCountsGrid counts={loadedImportBundle.counts} t={t} />
        ) : null}
        {loadedImportError ? <p className="error-text">{loadedImportError}</p> : null}
      </div>
      <div className="stack">
        <div className="section-header compact-header">
          <strong>{t("settings.localBackups")}</strong>
          <span className="muted-text">{backups.length}</span>
        </div>
        {loadingBackups ? <p className="muted-text">{t("settings.loadingBackups")}</p> : null}
        {!loadingBackups && !backups.length ? (
          <p className="muted-text">{t("settings.noBackups")}</p>
        ) : null}
        {backups.map((backup) => (
          <div key={backup.backup_id} className="settings-backup-row">
            <div className="compact-stack settings-backup-copy">
              <strong>{backup.file_name}</strong>
              <span className="muted-text">{formatBackupMeta(backup, locale)}</span>
              <span className="setting-key">{backup.file_path}</span>
            </div>
            <div className="compact-stack settings-backup-actions">
              <button
                type="button"
                className="text-button"
                disabled={busy}
                onClick={() => onRestore(backup.backup_id)}
              >
                {t("settings.restoreBackup")}
              </button>
            </div>
          </div>
        ))}
      </div>
      {notice ? (
        <p className={notice.tone === "error" ? "error-text" : "muted-text"}>{notice.message}</p>
      ) : null}
    </section>
  );
}

function SnapshotCountsGrid({
  counts,
  t,
}: {
  counts: DataExportBundle["counts"];
  t: Translator;
}) {
  return (
    <div className="key-value-grid settings-counts-grid">
      <div>
        <span className="muted-text">{t("settings.snapshotSettings")}</span>
        <strong>{counts.settings}</strong>
      </div>
      <div>
        <span className="muted-text">{t("settings.snapshotInputs")}</span>
        <strong>{counts.canonical_inputs}</strong>
      </div>
      <div>
        <span className="muted-text">{t("settings.snapshotDrafts")}</span>
        <strong>{counts.work_item_drafts}</strong>
      </div>
      <div>
        <span className="muted-text">{t("settings.snapshotWorkItems")}</span>
        <strong>{counts.confirmed_work_items}</strong>
      </div>
      <div>
        <span className="muted-text">{t("settings.snapshotBlocks")}</span>
        <strong>{counts.schedule_blocks}</strong>
      </div>
      <div>
        <span className="muted-text">{t("settings.snapshotLogs")}</span>
        <strong>{counts.log_events}</strong>
      </div>
    </div>
  );
}

function SettingRow({
  item,
  tooltip,
  presentation,
  showKey,
  t,
  onCommit,
}: {
  item: SettingItem;
  tooltip?: HelpTooltipEntry;
  presentation?: SettingPresentation;
  showKey: boolean;
  t: Translator;
  onCommit: (value: unknown) => void;
}) {
  const { locale } = useI18n();
  const control = presentation?.control ?? inferControlKind(item.value_json);
  const [draftValue, setDraftValue] = useState(() => toDraftValue(item.value_json, control));
  const [draftError, setDraftError] = useState("");

  useEffect(() => {
    setDraftError("");
    setDraftValue(toDraftValue(item.value_json, control));
  }, [control, item.value_json]);

  const label = presentation ? t(presentation.labelKey) : item.key;
  const description = tooltip ? localizeI18nRecord(tooltip.body, locale) : "";

  const renderLabel = () => (
    <div className="setting-heading">
      <div className="setting-label">
        <span>{label}</span>
        {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
      </div>
      {description ? <p className="setting-description">{description}</p> : null}
      {tooltip?.related_manual_entry ? (
        <button
          type="button"
          className="setting-manual-link"
          onClick={() => openManualEntry(tooltip.related_manual_entry ?? "")}
        >
          {t("settings.openManualEntry")}
        </button>
      ) : null}
      {showKey ? <span className="setting-key">{item.key}</span> : null}
    </div>
  );

  if (control === "checkbox") {
    return (
      <div className="setting-row">
        {renderLabel()}
        <label className="setting-toggle">
          <span className="muted-text">{item.value_json ? t("settings.enabled") : t("settings.disabled")}</span>
          <input
            type="checkbox"
            checked={Boolean(item.value_json)}
            onChange={(event) => onCommit(event.target.checked)}
          />
        </label>
      </div>
    );
  }

  if (control === "select") {
    return (
      <div className="setting-row">
        {renderLabel()}
        <select value={String(item.value_json ?? "")} onChange={(event) => onCommit(event.target.value)}>
          {presentation?.options?.map((option) => (
            <option key={option.value} value={option.value}>
              {t(option.labelKey)}
            </option>
          ))}
        </select>
      </div>
    );
  }

  if (control === "json") {
    return (
      <div className="setting-row">
        {renderLabel()}
        <div className="setting-action-stack">
          <textarea rows={5} value={draftValue} onChange={(event) => setDraftValue(event.target.value)} />
          <div className="setting-action-row">
            <button
              type="button"
              className="text-button"
              onClick={() => {
                try {
                  setDraftError("");
                  onCommit(JSON.parse(draftValue));
                } catch (error) {
                  setDraftError(error instanceof Error ? error.message : t("settings.invalidJson"));
                }
              }}
            >
              {t("actions.save")}
            </button>
          </div>
          {draftError ? <p className="error-text">{draftError}</p> : null}
        </div>
      </div>
    );
  }

  const inputType = control === "number" ? "number" : control === "time" ? "time" : "text";

  return (
    <div className="setting-row">
      {renderLabel()}
      <div className="setting-action-stack">
        <div className="setting-action-row">
          <input type={inputType} value={draftValue} onChange={(event) => setDraftValue(event.target.value)} />
          <button
            type="button"
            className="text-button"
            onClick={() => {
              if (control === "number") {
                onCommit(Number(draftValue));
                return;
              }
              onCommit(draftValue);
            }}
          >
            {t("actions.save")}
          </button>
        </div>
      </div>
    </div>
  );
}

function inferControlKind(value: unknown): SettingControlKind {
  if (typeof value === "boolean") return "checkbox";
  if (typeof value === "number") return "number";
  if (typeof value === "object" && value !== null) return "json";
  return "text";
}

function toDraftValue(value: unknown, control: SettingControlKind): string {
  if (control === "json") {
    return typeof value === "object" && value !== null ? JSON.stringify(value, null, 2) : "";
  }
  return String(value ?? "");
}

function downloadJsonFile(fileName: string, payload: unknown) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}

function extractBundleLocale(bundle: DataExportBundle): "zh-CN" | "en-US" {
  const locale = bundle.settings.find((item) => item.key === "language.ui_language")?.value_json;
  return locale === "en-US" ? "en-US" : "zh-CN";
}

function formatBackupMeta(backup: LocalBackupRecord, locale: "zh-CN" | "en-US"): string {
  const sizeKb = Math.max(1, Math.round(backup.size_bytes / 1024));
  return `${formatDateTimeForLocale(locale, backup.exported_at)} · ${sizeKb} KB`;
}

function localizeI18nRecord(
  value: Record<string, string>,
  locale: "zh-CN" | "en-US",
): string {
  return value[locale] ?? value["en-US"] ?? value["zh-CN"] ?? Object.values(value)[0] ?? "";
}

function openManualEntry(entryId: string) {
  if (!entryId) {
    return;
  }
  window.dispatchEvent(new CustomEvent("taskos:open-manual-entry", { detail: { entryId } }));
}
