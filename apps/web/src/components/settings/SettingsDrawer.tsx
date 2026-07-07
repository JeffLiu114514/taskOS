import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useI18n } from "../../i18n";
import { HelpTooltip } from "../help/HelpTooltip";
import { indexTooltipRegistry } from "../../help/tooltipRegistry";

export function SettingsDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { t, locale, setLocale } = useI18n();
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

  const grouped = useMemo(() => {
    const items = query.data ?? [];
    const needle = search.trim().toLowerCase();
    const matchesSearch = (key: string, extras: string[] = []) => {
      if (!needle) return true;
      const tooltip = tooltips[key];
      const values = [
        key,
        ...extras,
        tooltip?.title["zh-CN"],
        tooltip?.title["en-US"],
        tooltip?.body["zh-CN"],
        tooltip?.body["en-US"],
      ].filter(Boolean);
      return values.some((value) => String(value).toLowerCase().includes(needle));
    };

    return {
      showUiLanguage: matchesSearch("language.ui_language", ["ui language"]),
      showVaultPath: matchesSearch("system.vault_path", [
        "vault path",
        metaQuery.data?.vault_path ?? "",
        metaQuery.data?.db_path ?? "",
      ]),
      general: items.filter((item) => item.key === "language.agent_output_language" && matchesSearch(item.key)),
      automation: items.filter((item) => item.key.startsWith("automation.") && matchesSearch(item.key)),
      calendar: items.filter(
        (item) =>
          ["calendar.default_deadline_time", "calendar.external_events_locked_by_default", "calendar.working_hours"].includes(
            item.key,
          ) && matchesSearch(item.key),
      ),
      dataSync: items.filter((item) => item.key === "calendar.auto_import_calendar_items" && matchesSearch(item.key)),
      privacy: items.filter((item) => item.key.startsWith("privacy.") && matchesSearch(item.key)),
      models: items.filter((item) => item.key.startsWith("models.") && matchesSearch(item.key)),
      advanced: items.filter(
        (item) =>
          ["language.fixed_agent_language", "language.task_title_language"].includes(item.key) &&
          matchesSearch(item.key),
      ),
    };
  }, [metaQuery.data, query.data, search, tooltips]);

  const hasResults =
    grouped.showUiLanguage ||
    grouped.showVaultPath ||
    [
      grouped.general,
      grouped.automation,
      grouped.calendar,
      grouped.dataSync,
      grouped.privacy,
      grouped.models,
      grouped.advanced,
    ].some((items) => items.length > 0);

  if (!open) return null;

  return (
    <div className="drawer drawer-right">
      <div className="section-header">
        <h3>{t("settings.title")}</h3>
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
      <section className="stack">
        <h4>{t("settings.general")}</h4>
        {grouped.showUiLanguage ? (
          <div className="setting-row">
            <div className="setting-label">
              <span>UI Language</span>
            </div>
            <select
              value={locale}
              onChange={(event) => {
                const nextLocale = event.target.value as "zh-CN" | "en-US";
                setLocale(nextLocale);
                mutation.mutate({ key: "language.ui_language", value: nextLocale });
              }}
            >
              <option value="zh-CN">zh-CN</option>
              <option value="en-US">en-US</option>
            </select>
          </div>
        ) : null}
        {grouped.general.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      <section className="stack">
        <h4>{t("settings.automation")}</h4>
        {grouped.automation.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      <section className="stack">
        <h4>{t("settings.calendar")}</h4>
        {grouped.calendar.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      <section className="stack">
        <h4>{t("settings.dataSync")}</h4>
        {grouped.showVaultPath && metaQuery.data ? (
          <div className="setting-row">
            <div className="setting-label">
              <span>{t("settings.vaultPath")}</span>
            </div>
            <div className="stack">
              <input value={metaQuery.data.vault_path} readOnly />
              <small>{metaQuery.data.db_path}</small>
            </div>
          </div>
        ) : null}
        {grouped.dataSync.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      <section className="stack">
        <h4>{t("settings.privacy")}</h4>
        {grouped.privacy.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      <section className="stack">
        <h4>{t("settings.modelsShortcut")}</h4>
        {grouped.models.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      <section className="stack">
        <h4>{t("settings.advanced")}</h4>
        {grouped.advanced.map((item) => (
          <SettingRow key={item.key} item={item} onChange={(value) => mutation.mutate({ key: item.key, value })} />
        ))}
      </section>
      {!hasResults ? <p>{t("settings.noResults")}</p> : null}
    </div>
  );

  function SettingRow({
    item,
    onChange,
  }: {
    item: { key: string; value_json: unknown };
    onChange: (value: unknown) => void;
  }) {
    const tooltip = tooltips[item.key];
    const [jsonValue, setJsonValue] = useState(() =>
      typeof item.value_json === "object" && item.value_json !== null ? JSON.stringify(item.value_json, null, 2) : "",
    );
    const [jsonError, setJsonError] = useState("");

    useEffect(() => {
      if (typeof item.value_json === "object" && item.value_json !== null) {
        setJsonValue(JSON.stringify(item.value_json, null, 2));
      }
    }, [item.value_json]);

    return (
      <div className="setting-row">
        <div className="setting-label">
          <span>{item.key}</span>
          {tooltip ? <HelpTooltip title={tooltip.title} body={tooltip.body} /> : null}
        </div>
        {typeof item.value_json === "boolean" ? (
          <input type="checkbox" checked={item.value_json} onChange={(event) => onChange(event.target.checked)} />
        ) : typeof item.value_json === "number" ? (
          <input type="number" value={item.value_json} onChange={(event) => onChange(Number(event.target.value))} />
        ) : typeof item.value_json === "string" ? (
          <input value={item.value_json} onChange={(event) => onChange(event.target.value)} />
        ) : (
          <div className="stack">
            <textarea rows={5} value={jsonValue} onChange={(event) => setJsonValue(event.target.value)} />
            <button
              type="button"
              className="text-button"
              onClick={() => {
                try {
                  setJsonError("");
                  onChange(JSON.parse(jsonValue));
                } catch (error) {
                  setJsonError(error instanceof Error ? error.message : "Invalid JSON");
                }
              }}
            >
              {t("actions.save")}
            </button>
            {jsonError ? <p className="error-text">{jsonError}</p> : null}
          </div>
        )}
      </div>
    );
  }
}
