import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import type { ConfirmedWorkItem, ScheduleBlock } from "@taskos/shared-schemas";
import { api, type ScheduleOption } from "../../api/client";
import { useI18n } from "../../i18n";
import { ScheduleOptionsOverlay } from "../scheduler/ScheduleOptionsOverlay";
import { ConstraintPanel } from "./ConstraintPanel";
import { SourcePanel } from "./SourcePanel";
import { useMemo, useState } from "react";

type SelectedItem =
  | { kind: "work-item"; item: ConfirmedWorkItem }
  | { kind: "schedule-block"; block: ScheduleBlock; parent?: ConfirmedWorkItem };

export function WorkItemDrawer({
  selected,
  onClose,
}: {
  selected: SelectedItem | null;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [options, setOptions] = useState<ScheduleOption[] | null>(null);
  const scheduleOptionsMutation = useMutation({
    mutationFn: (workItemId: string) => api.getScheduleOptions(workItemId),
    onSuccess: (data) => setOptions(data),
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
  const sourceInputId = useMemo(() => getSourceInputId(item), [item]);
  const sourceInputQuery = useQuery({
    queryKey: ["input", sourceInputId],
    queryFn: () => api.getInput(sourceInputId!),
    enabled: Boolean(sourceInputId),
  });

  if (!selected) return null;

  const title = selected.kind === "work-item" ? selected.item.title : selected.block.title;
  const typeLabel =
    selected.kind === "work-item"
      ? selected.item.kind === "task"
        ? t("workItem.typeTask")
        : t("workItem.typeEvent")
      : t("workItem.typeScheduleBlock");
  const workItemPayload = selected.kind === "work-item" ? getWorkItemPayload(selected.item) : getWorkItemPayload(item);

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
              {selected.kind === "work-item" ? <span className="badge badge-muted">{selected.item.status}</span> : null}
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
                  <strong>{formatDateTime(selected.item.deadline_at, t("workItem.none"))}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.startTime")}</span>
                  <strong>{formatDateTime(selected.item.start_at, t("workItem.notFixed"))}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.endTime")}</span>
                  <strong>{formatDateTime(selected.item.end_at, t("workItem.notFixed"))}</strong>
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
                  <strong>{selected.item.status}</strong>
                </div>
              </div>
              {selected.item.kind === "task" ? (
                <button
                  type="button"
                  className="primary-button"
                  disabled={scheduleOptionsMutation.isPending}
                  onClick={() => scheduleOptionsMutation.mutate(selected.item.id)}
                >
                  {t("actions.schedule")}
                </button>
              ) : null}
            </section>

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
                { label: t("workItem.confirmedAt"), value: formatDateTime(selected.item.provenance.confirmed_at, t("workItem.none")) },
                { label: t("workItem.sourceInputIds"), value: getStringList(selected.item.provenance.source_input_ids).join(", ") || t("workItem.none") },
              ]}
            />
          </>
        ) : (
          <>
            <section className="drawer-section stack">
              <h4>{t("workItem.when")}</h4>
              <div className="key-value-grid">
                <div>
                  <span className="muted-text">{t("workItem.startTime")}</span>
                  <strong>{formatDateTime(selected.block.start_at, t("workItem.none"))}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.endTime")}</span>
                  <strong>{formatDateTime(selected.block.end_at, t("workItem.none"))}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("workItem.status")}</span>
                  <strong>{selected.block.status}</strong>
                </div>
              </div>
            </section>

            <section className="drawer-section stack">
              <h4>{t("workItem.plan")}</h4>
              <div className="compact-stack">
                <strong>{t("workItem.reasonCodes")}</strong>
                {selected.block.reason_codes.length ? (
                  <div className="inline-tags">
                    {selected.block.reason_codes.map((code) => (
                      <span key={`${selected.block.id}:${code}`} className="badge badge-muted">
                        {code}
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
                  onClick={() => unscheduleMutation.mutate(selected.block.id)}
                >
                  {t("workItem.unschedule")}
                </button>
              </div>
            </section>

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
        )}
      </div>
      {selected.kind === "work-item" && options ? (
        <ScheduleOptionsOverlay
          workItemId={selected.item.id}
          options={options}
          onClose={() => setOptions(null)}
        />
      ) : null}
    </>
  );

  function openParentTask(workItemId: string) {
    navigate(`/calendar?workItemId=${encodeURIComponent(workItemId)}`);
  }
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

function stringOrFallback(value: unknown, fallback: string) {
  return typeof value === "string" && value.length > 0 ? value : fallback;
}

function formatDateTime(value: unknown, fallback: string) {
  if (typeof value !== "string" || !value) {
    return fallback;
  }
  return new Date(value).toLocaleString();
}

function getObject(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}
