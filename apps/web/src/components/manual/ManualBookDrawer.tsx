import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type ManualEntry } from "../../api/client";
import { useI18n } from "../../i18n";

export function ManualBookDrawer({
  open,
  requestedEntryId,
  onClose,
}: {
  open: boolean;
  requestedEntryId?: string | null;
  onClose: () => void;
}) {
  const { locale, t } = useI18n();
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const indexQuery = useQuery({
    queryKey: ["manual"],
    queryFn: api.getManualIndex,
    enabled: open,
  });
  const searchQuery = useQuery({
    queryKey: ["manual", "search", search.trim()],
    queryFn: () => api.searchManual(search.trim()),
    enabled: open && search.trim().length > 0,
  });

  const allEntries = indexQuery.data ?? [];
  const results = search.trim().length > 0 ? searchQuery.data ?? [] : allEntries;
  const entryMap = useMemo<Map<string, ManualEntry>>(() => new Map(allEntries.map((entry) => [entry.id, entry])), [allEntries]);

  useEffect(() => {
    if (!open) {
      setSearch("");
      setSelectedId(null);
    }
  }, [open]);

  useEffect(() => {
    if (!open || !requestedEntryId) {
      return;
    }
    setSearch("");
    setSelectedId(requestedEntryId);
  }, [open, requestedEntryId]);

  useEffect(() => {
    if (!open) {
      return;
    }
    if (results.length === 0) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || (!results.some((entry) => entry.id === selectedId) && !entryMap.has(selectedId))) {
      setSelectedId(results[0].id);
    }
  }, [entryMap, open, results, selectedId]);

  if (!open) return null;

  const selectedEntry =
    (selectedId ? entryMap.get(selectedId) ?? results.find((entry) => entry.id === selectedId) ?? null : null) ??
    results[0] ??
    null;

  return (
    <div className="drawer drawer-right drawer-manual">
      <div className="section-header">
        <div className="compact-stack">
          <h3>{t("manual.title")}</h3>
          <p className="muted-text">{t("manual.subtitle")}</p>
        </div>
        <button type="button" className="text-button" onClick={onClose}>
          {t("actions.cancel")}
        </button>
      </div>
      <div className="manual-drawer-layout">
        <section className="panel compact-stack manual-search-panel">
          <label className="field">
            <span>{t("manual.search")}</span>
            <input
              aria-label={t("manual.search")}
              placeholder={t("manual.searchPlaceholder")}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <div className="section-header">
            <strong>{t("manual.results")}</strong>
            <span className="muted-text">{results.length} {t("manual.resultsCountSuffix")}</span>
          </div>
          {indexQuery.isPending || searchQuery.isPending ? <p>{t("manual.loading")}</p> : null}
          {!indexQuery.isPending && !searchQuery.isPending && results.length === 0 ? (
            <p className="muted-text">{t("manual.noResults")}</p>
          ) : null}
          <div className="manual-result-list">
            {results.map((entry) => {
              const selected = entry.id === selectedEntry?.id;
              return (
                <button
                  key={entry.id}
                  type="button"
                  className={`manual-result-button${selected ? " selected" : ""}`}
                  onClick={() => setSelectedId(entry.id)}
                >
                  <span className="manual-entry-id">{entry.id}</span>
                  <strong>{localizeText(entry.title, locale)}</strong>
                  <span className="muted-text">{localizeText(entry.summary, locale)}</span>
                  {entry.settings_paths.length ? (
                    <div className="inline-tags">
                      {entry.settings_paths.slice(0, 2).map((settingPath) => (
                        <span key={`${entry.id}:${settingPath}`} className="badge badge-muted">
                          {settingPath}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </button>
              );
            })}
          </div>
        </section>
        <section className="panel compact-stack manual-detail-panel">
          {!selectedEntry ? <p className="muted-text">{t("manual.chooseEntry")}</p> : null}
          {selectedEntry ? (
            <>
              <div className="compact-stack detail-header-copy">
                <span className="manual-entry-id">{selectedEntry.id}</span>
                <h3>{localizeText(selectedEntry.title, locale)}</h3>
                <p>{localizeText(selectedEntry.summary, locale)}</p>
              </div>

              {selectedEntry.settings_paths.length ? (
                <div className="compact-stack">
                  <strong>{t("manual.settingsPaths")}</strong>
                  <div className="inline-tags">
                    {selectedEntry.settings_paths.map((settingPath) => (
                      <span key={`${selectedEntry.id}:path:${settingPath}`} className="badge badge-muted">
                        {settingPath}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}

              {selectedEntry.user_intents.length ? (
                <div className="compact-stack">
                  <strong>{t("manual.userIntents")}</strong>
                  <ul className="manual-section-list">
                    {selectedEntry.user_intents.map((intent) => (
                      <li key={`${selectedEntry.id}:intent:${intent}`}>{intent}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {selectedEntry.steps.length ? (
                <div className="compact-stack">
                  <strong>{t("manual.steps")}</strong>
                  <ol className="manual-section-list">
                    {selectedEntry.steps.map((step) => (
                      <li key={`${selectedEntry.id}:step:${step}`}>{step}</li>
                    ))}
                  </ol>
                </div>
              ) : null}

              {selectedEntry.caveats.length ? (
                <div className="compact-stack">
                  <strong>{t("manual.caveats")}</strong>
                  <ul className="manual-section-list">
                    {selectedEntry.caveats.map((caveat) => (
                      <li key={`${selectedEntry.id}:caveat:${caveat}`}>{caveat}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {selectedEntry.related_entries.length ? (
                <div className="compact-stack">
                  <strong>{t("manual.relatedEntries")}</strong>
                  <div className="inline-tags">
                    {selectedEntry.related_entries.map((relatedId) => {
                      const relatedEntry = entryMap.get(relatedId);
                      return (
                        <button
                          key={`${selectedEntry.id}:related:${relatedId}`}
                          type="button"
                          className="text-button manual-related-button"
                          onClick={() => openEntry(relatedId)}
                        >
                          {relatedEntry ? localizeText(relatedEntry.title, locale) : relatedId}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : null}
            </>
          ) : null}
        </section>
      </div>
    </div>
  );

  function openEntry(entryId: string) {
    setSearch("");
    setSelectedId(entryId);
  }
}

function localizeText(value: Record<string, string>, locale: "zh-CN" | "en-US") {
  return value[locale] ?? value["en-US"] ?? value["zh-CN"] ?? Object.values(value)[0] ?? "";
}
