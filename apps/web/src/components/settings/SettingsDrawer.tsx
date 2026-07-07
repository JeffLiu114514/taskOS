import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type HelpTooltipEntry } from "../../api/client";
import { useI18n } from "../../i18n";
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

export function SettingsDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { t, setLocale } = useI18n();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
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
    <div className="drawer drawer-right">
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
          {section.items.map((item) => (
            <SettingRow
              key={item.key}
              item={item}
              tooltip={tooltips[item.key]}
              presentation={SETTING_PRESENTATIONS[item.key]}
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

function SettingRow({
  item,
  tooltip,
  presentation,
  t,
  onCommit,
}: {
  item: SettingItem;
  tooltip?: HelpTooltipEntry;
  presentation?: SettingPresentation;
  t: Translator;
  onCommit: (value: unknown) => void;
}) {
  const control = presentation?.control ?? inferControlKind(item.value_json);
  const [draftValue, setDraftValue] = useState(() => toDraftValue(item.value_json, control));
  const [draftError, setDraftError] = useState("");

  useEffect(() => {
    setDraftError("");
    setDraftValue(toDraftValue(item.value_json, control));
  }, [control, item.value_json]);

  const label = presentation ? t(presentation.labelKey) : item.key;

  const renderLabel = () => (
    <div className="setting-heading">
      <div className="setting-label">
        <span>{label}</span>
        {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
      </div>
      <span className="setting-key">{item.key}</span>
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
