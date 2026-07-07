import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import type { ConfirmedWorkItem, ScheduleBlock } from "@taskos/shared-schemas";
import { getApiErrorMessage } from "../../api/errors";
import { api, type ScheduleOption } from "../../api/client";
import { formatWorkItemStatusLabel } from "../../i18n/domainLabels";
import { useI18n } from "../../i18n";
import { formatDateTimeForLocale, formatTimeForLocale } from "../../i18n/format";
import { formatReasonCodeLabel } from "../../i18n/reasonCodes";
import { ScheduleOptionsOverlay } from "../scheduler/ScheduleOptionsOverlay";
import { ConstraintPanel } from "./ConstraintPanel";
import { SourcePanel } from "./SourcePanel";

type SelectedItem =
  | { kind: "work-item"; item: ConfirmedWorkItem }
  | { kind: "schedule-block"; block: ScheduleBlock; parent?: ConfirmedWorkItem };

type PublishedCalendarState = {
  provider: string;
  mode?: string;
  status?: string;
  calendar_id?: string;
  account_email?: string | null;
  external_event_id?: string;
  published_at?: string;
};

export function WorkItemDrawer({
  selected,
  onClose,
}: {
  selected: SelectedItem | null;
  onClose: () => void;
}) {
  const { locale, t } = useI18n();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [options, setOptions] = useState<ScheduleOption[] | null>(null);
  const [publishDialogOpen, setPublishDialogOpen] = useState(false);
  const [blockOverride, setBlockOverride] = useState<ScheduleBlock | null>(null);
  const [scheduleOptionsError, setScheduleOptionsError] = useState("");

  useEffect(() => {
    setOptions(null);
    setPublishDialogOpen(false);
    setBlockOverride(null);
    setScheduleOptionsError("");
  }, [selected?.kind === "schedule-block" ? selected.block.id : selected?.kind === "work-item" ? selected.item.id : null]);

  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: api.getSettings,
    enabled: Boolean(selected),
  });
  const scheduleBlocksQuery = useQuery({
    queryKey: ["schedule-blocks"],
    queryFn: api.getScheduleBlocks,
    enabled: Boolean(selected),
  });
  const settingsMap = useMemo(
    () => new Map((settingsQuery.data ?? []).map((item) => [item.key, item.value_json])),
    [settingsQuery.data],
  );

  const scheduleOptionsMutation = useMutation({
    mutationFn: (workItemId: string) => api.getScheduleOptions(workItemId),
    onSuccess: (data) => {
      setScheduleOptionsError("");
      setOptions(data);
    },
    onError: (error) => setScheduleOptionsError(getApiErrorMessage(error, t)),
  });
  const publishMutation = useMutation({
    mutationFn: (blockId: string) => api.publishScheduleBlock(blockId),
    onSuccess: async (updated) => {
      setBlockOverride(updated);
      setPublishDialogOpen(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
  });
  const unpublishMutation = useMutation({
    mutationFn: (blockId: string) => api.unpublishScheduleBlock(blockId),
    onSuccess: async (updated) => {
      setBlockOverride(updated);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
  });
  const unscheduleMutation = useMutation({
    mutationFn: (blockId: string) => api.unschedule(blockId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] }),
      ]);
      onClose();
    },
  });

  const item = selected?.kind === "work-item" ? selected.item : selected?.parent;
  const currentBlock = selected?.kind === "schedule-block" ? blockOverride ?? selected.block : null;
  const sourceInputId = useMemo(() => getSourceInputId(item), [item]);
  const sourceInputQuery = useQuery({
    queryKey: ["input", sourceInputId],
    queryFn: () => api.getInput(sourceInputId!),
    enabled: Boolean(sourceInputId),
  });
  const linkedScheduleBlock =
    selected?.kind === "work-item"
      ? (scheduleBlocksQuery.data ?? []).find((block) => block.work_item_id === selected.item.id) ?? null
      : currentBlock;
  const publishTargetBlock = selected?.kind === "schedule-block" ? currentBlock : linkedScheduleBlock;

  if (!selected) return null;

  const title = selected.kind === "work-item" ? selected.item.title : currentBlock?.title ?? selected.block.title;
  const typeLabel =
    selected.kind === "work-item"
      ? selected.item.kind === "task"
        ? t("workItem.typeTask")
        : t("workItem.typeEvent")
      : t("workItem.typeScheduleBlock");
  const workItemPayload = selected.kind === "work-item" ? getWorkItemPayload(selected.item) : getWorkItemPayload(item);
  const publishedCalendar = publishTargetBlock ? getPublishedCalendarState(publishTargetBlock.payload) : null;
  const googleCalendarAuthState = String(
    settingsMap.get("sources.google_calendar.primary.auth_state") ?? "disconnected",
  ) as "disconnected" | "stub_connected" | "oauth_connected";
  const googleCalendarConnected = googleCalendarAuthState !== "disconnected";
  const googleCalendarAccount = stringOrNull(settingsMap.get("sources.google_calendar.primary.account_email"));
  const defaultWriteCalendar =
    stringOrNull(settingsMap.get("sources.google_calendar.primary.default_write_calendar")) ?? "primary";
  const askBeforeCalendarPublish = Boolean(settingsMap.get("automation.ask_before_calendar_publish") ?? true);
  const publishError = publishMutation.error
    ? getApiErrorMessage(publishMutation.error, t)
    : unpublishMutation.error
      ? getApiErrorMessage(unpublishMutation.error, t)
      : "";

  return (
    <>
      <div className="drawer drawer-right drawer-detail">
        <div className="section-header">
          <div className="compact-stack">
            <div className="inline-tags">
              <span className="badge">{typeLabel}</span>
              {selected.kind === "work-item" && selected.item.kind === "event" && selected.item.locked ? (
                <span className="badge badge-muted">{t("workItem.locked")}</span>
              ) : null}
              {selected.kind === "work-item" ? (
                <span className="badge badge-muted">{formatWorkItemStatusLabel(t, selected.item.status)}</span>
              ) : null}
              {selected.kind === "schedule-block" && publishedCalendar ? (
                <span className="badge badge-muted">
                  {publishedCalendar.mode === "oauth_live"
                    ? t("workItem.publishStatusPublishedLive")
                    : t("workItem.publishStatusPublishedStub")}
                </span>
              ) : null}
            </div>
            <h3>{title}</h3>
            {selected.kind === "work-item" && selected.item.project ? <p>{selected.item.project}</p> : null}
          </div>
          <button type="button" className="text-button" onClick={onClose}>
            {t("actions.cancel")}
          </button>
        </div>

        {selected.kind === "work-item" ? (
          <>
            <section className="drawer-section stack">
              <h4>{t("workItem.when")}</h4>
              <div className="key-value-grid">
                <div>
                  <span className="muted-text">{t("workItem.deadline")}</span>
                  <strong>{formatDateTime(selected.item.deadline_at, t("workItem.none"), locale)}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.startTime")}</span>
                  <strong>{formatDateTime(selected.item.start_at, t("workItem.notFixed"), locale)}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.endTime")}</span>
                  <strong>{formatDateTime(selected.item.end_at, t("workItem.notFixed"), locale)}</strong>
                </div>
              </div>
            </section>

            <section className="drawer-section stack">
              <h4>{t("workItem.plan")}</h4>
              <div className="key-value-grid">
                <div>
                  <span className="muted-text">{t("workItem.priority")}</span>
                  <strong>{selected.item.priority_score}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.duration")}</span>
                  <strong>{selected.item.estimated_duration_min ?? 60} min</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.status")}</span>
                  <strong>{formatWorkItemStatusLabel(t, selected.item.status)}</strong>
                </div>
              </div>
              {selected.item.kind === "task" ? (
                <button
                  type="button"
                  className="primary-button"
                  disabled={scheduleOptionsMutation.isPending}
                  onClick={() => {
                    setScheduleOptionsError("");
                    scheduleOptionsMutation.mutate(selected.item.id);
                  }}
                >
                  {t("actions.schedule")}
                </button>
              ) : null}
              {scheduleOptionsError ? <p className="error-text">{scheduleOptionsError}</p> : null}
            </section>

            {selected.item.kind === "task" && publishTargetBlock ? (
              <CalendarPublishPanel
                publishedCalendar={publishedCalendar}
                googleCalendarAuthState={googleCalendarAuthState}
                googleCalendarConnected={googleCalendarConnected}
                googleCalendarAccount={googleCalendarAccount}
                defaultWriteCalendar={defaultWriteCalendar}
                errorMessage={publishError}
                onPublish={() => {
                  if (askBeforeCalendarPublish) {
                    setPublishDialogOpen(true);
                    return;
                  }
                  publishMutation.mutate(publishTargetBlock.id);
                }}
                onUnpublish={() => unpublishMutation.mutate(publishTargetBlock.id)}
                onOpenSources={() => navigate("/control-center")}
                busy={publishMutation.isPending || unpublishMutation.isPending}
              />
            ) : null}

            <SourcePanel
              sourceInput={sourceInputQuery.data}
              traceability={selected.item.traceability}
              provenance={selected.item.provenance}
              loading={sourceInputQuery.isPending}
            />
            <ConstraintPanel payload={workItemPayload} estimatedDurationMin={selected.item.estimated_duration_min} />
            <HistoryPanel
              rows={[
                { label: t("workItem.provenanceSource"), value: stringOrFallback(selected.item.provenance.source, t("workItem.unknown")) },
                { label: t("workItem.confirmedAt"), value: formatDateTime(selected.item.provenance.confirmed_at, t("workItem.none"), locale) },
                { label: t("workItem.sourceInputIds"), value: getStringList(selected.item.provenance.source_input_ids).join(", ") || t("workItem.none") },
              ]}
            />
          </>
        ) : currentBlock ? (
          <>
            <section className="drawer-section stack">
              <h4>{t("workItem.when")}</h4>
              <div className="key-value-grid">
                <div>
                  <span className="muted-text">{t("workItem.startTime")}</span>
                  <strong>{formatDateTime(currentBlock.start_at, t("workItem.none"), locale)}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.endTime")}</span>
                  <strong>{formatDateTime(currentBlock.end_at, t("workItem.none"), locale)}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.status")}</span>
                  <strong>{formatWorkItemStatusLabel(t, currentBlock.status)}</strong>
                </div>
              </div>
            </section>

            <section className="drawer-section stack">
              <h4>{t("workItem.plan")}</h4>
              <div className="compact-stack">
                <strong>{t("workItem.scheduleReasons")}</strong>
                {currentBlock.reason_codes.length ? (
                  <div className="inline-tags">
                    {currentBlock.reason_codes.map((code) => (
                      <span key={`${currentBlock.id}:${code}`} className="badge badge-muted">
                        {formatReasonCodeLabel(t, code)}
                      </span>
                    ))}
                  </div>
                ) : (
                  <span className="muted-text">{t("workItem.noneListed")}</span>
                )}
              </div>
              <div className="button-row">
                {item ? (
                  <button type="button" className="primary-button" onClick={() => openParentTask(item.id)}>
                    {t("workItem.openParentTask")}
                  </button>
                ) : null}
                <button
                  type="button"
                  className="text-button"
                  onClick={() => unscheduleMutation.mutate(currentBlock.id)}
                >
                  {t("workItem.unschedule")}
                </button>
              </div>
            </section>

            <CalendarPublishPanel
              publishedCalendar={publishedCalendar}
              googleCalendarAuthState={googleCalendarAuthState}
              googleCalendarConnected={googleCalendarConnected}
              googleCalendarAccount={googleCalendarAccount}
              defaultWriteCalendar={defaultWriteCalendar}
              errorMessage={publishError}
              onPublish={() => {
                if (askBeforeCalendarPublish) {
                  setPublishDialogOpen(true);
                  return;
                }
                publishMutation.mutate(currentBlock.id);
              }}
              onUnpublish={() => unpublishMutation.mutate(currentBlock.id)}
              onOpenSources={() => navigate("/control-center")}
              busy={publishMutation.isPending || unpublishMutation.isPending}
            />

            <SourcePanel
              sourceInput={sourceInputQuery.data}
              traceability={item?.traceability ?? {}}
              provenance={item?.provenance}
              loading={sourceInputQuery.isPending}
            />
            <ConstraintPanel payload={workItemPayload} estimatedDurationMin={item?.estimated_duration_min} />
            <HistoryPanel
              rows={[
                { label: t("workItem.parentTask"), value: item?.title ?? t("workItem.none") },
                { label: t("workItem.provenanceSource"), value: stringOrFallback(item?.provenance?.source, t("workItem.unknown")) },
                { label: t("workItem.sourceInputIds"), value: getStringList(item?.provenance?.source_input_ids).join(", ") || t("workItem.none") },
              ]}
            />
          </>
        ) : null}
      </div>
      {selected.kind === "work-item" && options ? (
        <ScheduleOptionsOverlay
          workItemId={selected.item.id}
          options={options}
          onClose={() => setOptions(null)}
        />
      ) : null}
      {publishTargetBlock && publishDialogOpen ? (
        <PublishConfirmOverlay
          block={publishTargetBlock}
          googleCalendarAuthState={googleCalendarAuthState}
          accountEmail={googleCalendarAccount}
          calendarId={defaultWriteCalendar}
          busy={publishMutation.isPending}
          onClose={() => setPublishDialogOpen(false)}
          onConfirm={() => publishMutation.mutate(publishTargetBlock.id)}
        />
      ) : null}
    </>
  );

  function openParentTask(workItemId: string) {
    navigate(`/calendar?workItemId=${encodeURIComponent(workItemId)}`);
  }
}

function CalendarPublishPanel({
  publishedCalendar,
  googleCalendarAuthState,
  googleCalendarConnected,
  googleCalendarAccount,
  defaultWriteCalendar,
  errorMessage,
  onPublish,
  onUnpublish,
  onOpenSources,
  busy,
}: {
  publishedCalendar: PublishedCalendarState | null;
  googleCalendarAuthState: "disconnected" | "stub_connected" | "oauth_connected";
  googleCalendarConnected: boolean;
  googleCalendarAccount: string | null;
  defaultWriteCalendar: string;
  errorMessage: string;
  onPublish: () => void;
  onUnpublish: () => void;
  onOpenSources: () => void;
  busy: boolean;
}) {
  const { locale, t } = useI18n();

  return (
    <section className="drawer-section stack">
      <h4>{t("workItem.calendarPublish")}</h4>
      <div className="key-value-grid">
        <div>
          <span className="muted-text">{t("workItem.publishStatus")}</span>
          <strong>
            {publishedCalendar
              ? publishedCalendar.mode === "oauth_live"
                ? t("workItem.publishStatusPublishedLive")
                : t("workItem.publishStatusPublishedStub")
              : t("workItem.publishStatusNotPublished")}
          </strong>
        </div>
        <div>
          <span className="muted-text">{t("workItem.publishTargetCalendar")}</span>
          <strong>{publishedCalendar?.calendar_id ?? defaultWriteCalendar}</strong>
        </div>
        <div>
          <span className="muted-text">{t("workItem.publishAccount")}</span>
          <strong>{publishedCalendar?.account_email ?? googleCalendarAccount ?? t("workItem.none")}</strong>
        </div>
        {publishedCalendar?.published_at ? (
          <div>
            <span className="muted-text">{t("workItem.publishedAt")}</span>
            <strong>{formatDateTime(publishedCalendar.published_at, t("workItem.none"), locale)}</strong>
          </div>
        ) : null}
      </div>
      <p className="muted-text">
        {publishedCalendar
          ? publishedCalendar.mode === "oauth_live"
            ? t("workItem.publishLiveNotice")
            : t("workItem.publishStubNotice")
          : googleCalendarAuthState === "oauth_connected"
            ? t("workItem.publishLiveReadyNote")
            : googleCalendarAuthState === "stub_connected"
              ? t("workItem.publishStubReadyNote")
            : t("workItem.publishConnectionRequired")}
      </p>
      {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
      <div className="button-row">
        {publishedCalendar ? (
          <button type="button" className="text-button" disabled={busy} onClick={onUnpublish}>
            {t("workItem.unpublishFromGoogleCalendar")}
          </button>
        ) : (
          <button type="button" className="primary-button" disabled={!googleCalendarConnected || busy} onClick={onPublish}>
            {t("workItem.publishToGoogleCalendar")}
          </button>
        )}
        {googleCalendarAuthState === "disconnected" ? (
          <button type="button" className="text-button" onClick={onOpenSources}>
            {t("workItem.openSources")}
          </button>
        ) : null}
      </div>
    </section>
  );
}

function PublishConfirmOverlay({
  block,
  googleCalendarAuthState,
  accountEmail,
  calendarId,
  busy,
  onClose,
  onConfirm,
}: {
  block: ScheduleBlock;
  googleCalendarAuthState: "disconnected" | "stub_connected" | "oauth_connected";
  accountEmail: string | null;
  calendarId: string;
  busy: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const { locale, t } = useI18n();

  return (
    <div className="overlay-backdrop">
      <div className="overlay-card">
        <div className="section-header">
          <h3>{t("workItem.publishDialogTitle")}</h3>
          <button type="button" className="text-button" onClick={onClose}>
            {t("actions.cancel")}
          </button>
        </div>
        <p>
          {googleCalendarAuthState === "oauth_connected"
            ? t("workItem.publishDialogBodyLive")
            : t("workItem.publishDialogBody")}
        </p>
        <div className="key-value-grid">
          <div>
            <span className="muted-text">{t("workItem.publishTargetCalendar")}</span>
            <strong>{calendarId}</strong>
          </div>
          <div>
            <span className="muted-text">{t("workItem.publishAccount")}</span>
            <strong>{accountEmail ?? t("workItem.none")}</strong>
          </div>
          <div>
            <span className="muted-text">{t("workItem.when")}</span>
            <strong>
              {formatDateTimeForLocale(locale, block.start_at)} - {formatTimeForLocale(locale, block.end_at)}
            </strong>
          </div>
        </div>
        <div className="button-row">
          <button type="button" className="primary-button" disabled={busy} onClick={onConfirm}>
            {t("workItem.confirmPublish")}
          </button>
          <button type="button" className="text-button" disabled={busy} onClick={onClose}>
            {t("actions.cancel")}
          </button>
        </div>
      </div>
    </div>
  );
}

function HistoryPanel({ rows }: { rows: Array<{ label: string; value: string }> }) {
  const { t } = useI18n();
  return (
    <section className="drawer-section stack">
      <h4>{t("workItem.history")}</h4>
      <div className="key-value-grid">
        {rows.map((row) => (
          <div key={row.label}>
            <span className="muted-text">{row.label}</span>
            <strong>{row.value}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}

function getWorkItemPayload(item: ConfirmedWorkItem | undefined): Record<string, unknown> {
  const payload = (item as (ConfirmedWorkItem & { payload?: unknown }) | undefined)?.payload;
  return getObject(payload);
}

function getPublishedCalendarState(value: unknown): PublishedCalendarState | null {
  const payload = getObject(value);
  const externalCalendar = getObject(payload.external_calendar);
  if (externalCalendar.provider !== "google_calendar") {
    return null;
  }
  return {
    provider: "google_calendar",
    mode: stringOrNull(externalCalendar.mode) ?? undefined,
    status: stringOrNull(externalCalendar.status) ?? undefined,
    calendar_id: stringOrNull(externalCalendar.calendar_id) ?? undefined,
    account_email: stringOrNull(externalCalendar.account_email),
    external_event_id: stringOrNull(externalCalendar.external_event_id) ?? undefined,
    published_at: stringOrNull(externalCalendar.published_at) ?? undefined,
  };
}

function getSourceInputId(item: ConfirmedWorkItem | undefined): string | null {
  if (!item) {
    return null;
  }
  return getStringList(item.provenance.source_input_ids)[0] ?? null;
}

function getStringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((item): item is string => typeof item === "string" && item.length > 0);
}

function stringOrNull(value: unknown): string | null {
  return typeof value === "string" && value.trim().length > 0 ? value.trim() : null;
}

function stringOrFallback(value: unknown, fallback: string) {
  return typeof value === "string" && value.length > 0 ? value : fallback;
}

function formatDateTime(value: unknown, fallback: string, locale: "zh-CN" | "en-US") {
  if (typeof value !== "string" || !value) {
    return fallback;
  }
  return formatDateTimeForLocale(locale, value);
}

function getObject(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}
