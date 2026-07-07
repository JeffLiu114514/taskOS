import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ConfirmedWorkItem, ScheduleBlock } from "@taskos/shared-schemas";
import { api, type ScheduleOption } from "../../api/client";
import { useI18n } from "../../i18n";
import { ScheduleOptionsOverlay } from "../scheduler/ScheduleOptionsOverlay";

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

  if (!selected) return null;

  const item = selected.kind === "work-item" ? selected.item : selected.parent;
  const title = selected.kind === "work-item" ? selected.item.title : selected.block.title;

  return (
    <>
      <div className="drawer drawer-right">
        <div className="section-header">
          <div>
            <span className="badge">{selected.kind === "work-item" ? selected.item.kind : "schedule_block"}</span>
            <h3>{title}</h3>
          </div>
          <button type="button" className="text-button" onClick={onClose}>
            {t("actions.cancel")}
          </button>
        </div>
        {selected.kind === "work-item" ? (
          <>
            <section className="stack">
              <h4>When</h4>
              <p>Deadline: {selected.item.deadline_at ? new Date(selected.item.deadline_at).toLocaleString() : "None"}</p>
              <p>
                Event time:{" "}
                {selected.item.start_at ? new Date(selected.item.start_at).toLocaleString() : "Not fixed"}
              </p>
            </section>
            <section className="stack">
              <h4>Plan</h4>
              <p>Priority: {selected.item.priority_score}</p>
              <p>Duration: {selected.item.estimated_duration_min ?? 60} min</p>
              {selected.item.kind === "task" ? (
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => scheduleOptionsMutation.mutate(selected.item.id)}
                >
                  {t("actions.schedule")}
                </button>
              ) : null}
            </section>
            <section className="stack">
              <h4>Source</h4>
              <pre>{JSON.stringify(selected.item.traceability, null, 2)}</pre>
            </section>
          </>
        ) : (
          <>
            <section className="stack">
              <h4>When</h4>
              <p>{new Date(selected.block.start_at).toLocaleString()}</p>
              <p>{new Date(selected.block.end_at).toLocaleString()}</p>
            </section>
            {item ? (
              <section className="stack">
                <h4>Parent task</h4>
                <p>{item.title}</p>
              </section>
            ) : null}
            <button
              type="button"
              className="text-button"
              onClick={() => unscheduleMutation.mutate(selected.block.id)}
            >
              Unschedule
            </button>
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
}
