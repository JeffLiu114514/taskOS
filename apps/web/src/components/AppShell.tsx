import { NavLink, Outlet } from "react-router-dom";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ManualCaptureModal } from "./capture/ManualCaptureModal";
import { ManualBookDrawer } from "./manual/ManualBookDrawer";
import { SettingsDrawer } from "./settings/SettingsDrawer";
import { LogsDrawer } from "./logs/LogsDrawer";
import { api } from "../api/client";
import { useI18n } from "../i18n";

export function AppShell() {
  const { t } = useI18n();
  const [captureOpen, setCaptureOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [logsOpen, setLogsOpen] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const [manualEntryId, setManualEntryId] = useState<string | null>(null);
  const manualQuery = useQuery({ queryKey: ["manual"], queryFn: api.getManualIndex });

  useEffect(() => {
    const captureHandler = () => setCaptureOpen(true);
    const settingsHandler = () => setSettingsOpen(true);
    const logsHandler = () => setLogsOpen(true);
    const manualHandler = () => {
      setManualEntryId(null);
      setManualOpen(true);
    };
    const manualEntryHandler = (event: Event) => {
      const entryId =
        event instanceof CustomEvent && typeof event.detail?.entryId === "string" ? event.detail.entryId : null;
      setManualEntryId(entryId);
      setManualOpen(true);
    };

    window.addEventListener("taskos:open-capture", captureHandler);
    window.addEventListener("taskos:open-settings", settingsHandler);
    window.addEventListener("taskos:open-logs", logsHandler);
    window.addEventListener("taskos:open-manual", manualHandler);
    window.addEventListener("taskos:open-manual-entry", manualEntryHandler);

    return () => {
      window.removeEventListener("taskos:open-capture", captureHandler);
      window.removeEventListener("taskos:open-settings", settingsHandler);
      window.removeEventListener("taskos:open-logs", logsHandler);
      window.removeEventListener("taskos:open-manual", manualHandler);
      window.removeEventListener("taskos:open-manual-entry", manualEntryHandler);
    };
  }, []);

  const manualStatus = manualQuery.isPending
    ? t("app.manualLoading")
    : manualQuery.isError
      ? t("app.manualError")
      : `${manualQuery.data?.length ?? 0} ${t("app.manualLoaded")}`;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div>
          <h1>{t("app.title")}</h1>
          <p>{t("app.subtitle")}</p>
        </div>
        <nav className="stack">
          <NavLink to="/calendar">{t("nav.calendar")}</NavLink>
          <NavLink to="/inbox">{t("nav.inbox")}</NavLink>
          <NavLink to="/preference-chat">{t("nav.preferenceChat")}</NavLink>
          <NavLink to="/control-center">{t("nav.controlCenter")}</NavLink>
        </nav>
        <div className="stack sidebar-actions">
          <button type="button" className="primary-button" onClick={() => setCaptureOpen(true)}>
            {t("actions.capture")}
          </button>
          <button type="button" className="text-button" onClick={() => setSettingsOpen(true)}>
            {t("actions.settings")}
          </button>
          <button type="button" className="text-button" onClick={() => setLogsOpen(true)}>
            {t("actions.logs")}
          </button>
        </div>
        <div className="manual-hint compact-stack">
          <div className="manual-hint-header">
            <div className="compact-stack">
              <strong>{t("app.manualLabel")}</strong>
              <span className="muted-text">{manualStatus}</span>
            </div>
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setManualEntryId(null);
                setManualOpen(true);
              }}
            >
              {t("manual.open")}
            </button>
          </div>
          <span className="muted-text">{t("manual.hint")}</span>
        </div>
      </aside>
      <div className="content-shell">
        <Outlet />
      </div>
      <ManualCaptureModal open={captureOpen} onClose={() => setCaptureOpen(false)} />
      <ManualBookDrawer
        open={manualOpen}
        requestedEntryId={manualEntryId}
        onClose={() => {
          setManualOpen(false);
          setManualEntryId(null);
        }}
      />
      <SettingsDrawer open={settingsOpen} onClose={() => setSettingsOpen(false)} />
      <LogsDrawer open={logsOpen} onClose={() => setLogsOpen(false)} />
    </div>
  );
}
