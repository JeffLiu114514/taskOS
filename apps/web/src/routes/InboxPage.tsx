import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { WorkItemDraft } from "@taskos/shared-schemas";
import { api, type ScheduleOption } from "../api/client";
import { ScheduleOptionsOverlay } from "../components/scheduler/ScheduleOptionsOverlay";
import { useI18n } from "../i18n";

export function InboxPage() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const draftsQuery = useQuery({ queryKey: ["drafts"], queryFn: () => api.getDrafts("pending_review") });
  const [selectedDraft, setSelectedDraft] = useState<WorkItemDraft | null>(null);
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<"task" | "event" | "unknown">("task");
  const [deadlineAt, setDeadlineAt] = useState("");
  const [duration, setDuration] = useState(60);
  const [scheduleOverlay, setScheduleOverlay] = useState<{
    workItemId: string;
    options: ScheduleOption[];
  } | null>(null);

  useEffect(() => {
    const first = draftsQuery.data?.[0] ?? null;
    if (!selectedDraft && first) {
      hydrate(first);
    }
  }, [draftsQuery.data, selectedDraft]);

  const patchMutation = useMutation({
    mutationFn: () =>
      api.patchDraft(selectedDraft!.draft_id, {
        candidate_kind: kind,
        title,
        estimated_duration_min: duration,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      }),
    onSuccess: (draft) => hydrate(draft),
  });

  const confirmMutation = useMutation({
    mutationFn: (confirmKind: "task" | "event") =>
      api.confirmDraft(selectedDraft!.draft_id, {
        kind: confirmKind,
        title,
        estimated_duration_min: duration,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      const next = draftsQuery.data?.find((item) => item.draft_id !== selectedDraft?.draft_id) ?? null;
      if (next) hydrate(next);
      else setSelectedDraft(null);
    },
  });

  const confirmAndScheduleMutation = useMutation({
    mutationFn: async () => {
      const workItem = await api.confirmDraft(selectedDraft!.draft_id, {
        kind: "task",
        title,
        estimated_duration_min: duration,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      });
      const options = await api.getScheduleOptions(workItem.id);
      return { workItem, options };
    },
    onSuccess: async ({ workItem, options }) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      setSelectedDraft(null);
      setScheduleOverlay({ workItemId: workItem.id, options });
    },
  });

  const ignoreMutation = useMutation({
    mutationFn: () => api.ignoreDraft(selectedDraft!.draft_id),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      setSelectedDraft(null);
    },
  });

  const hasDrafts = (draftsQuery.data?.length ?? 0) > 0;

  return (
    <div className="page-grid two-column">
      <section className="panel">
        <div className="section-header">
          <h2>{t("inbox.title")}</h2>
        </div>
        <div className="stack">
          {draftsQuery.isPending ? <p className="muted-text">{t("inbox.loading")}</p> : null}
          {!draftsQuery.isPending && hasDrafts
            ? draftsQuery.data!.map((draft) => (
                <button key={draft.draft_id} type="button" className="panel small-card" onClick={() => hydrate(draft)}>
                  <strong>{String(draft.title.value)}</strong>
                  <span>{draft.candidate_kind}</span>
                </button>
              ))
            : null}
          {!draftsQuery.isPending && !hasDrafts ? <p>{t("inbox.empty")}</p> : null}
        </div>
      </section>
      <section className="panel">
        {selectedDraft ? (
          <div className="stack">
            <label className="field">
              <span>{t("inbox.kind")}</span>
              <select value={kind} onChange={(event) => setKind(event.target.value as "task" | "event" | "unknown")}> 
                <option value="task">task</option>
                <option value="event">event</option>
                <option value="unknown">unknown</option>
              </select>
            </label>
            <label className="field">
              <span>{t("inbox.titleField")}</span>
              <input value={title} onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label className="field">
              <span>{t("inbox.deadlineStart")}</span>
              <input type="datetime-local" value={deadlineAt} onChange={(event) => setDeadlineAt(event.target.value)} />
            </label>
            <label className="field">
              <span>{t("inbox.duration")}</span>
              <input type="number" value={duration} onChange={(event) => setDuration(Number(event.target.value))} />
            </label>
            <div className="button-row">
              <button type="button" className="text-button" onClick={() => patchMutation.mutate()}>
                {t("actions.save")}
              </button>
              <button type="button" className="primary-button" onClick={() => confirmMutation.mutate("task")}>
                {t("actions.confirmTask")}
              </button>
              <button type="button" className="primary-button secondary-button" onClick={() => confirmMutation.mutate("event")}>
                {t("actions.confirmEvent")}
              </button>
              <button type="button" className="primary-button" onClick={() => confirmAndScheduleMutation.mutate()}>
                {t("actions.confirmAndSchedule")}
              </button>
              <button type="button" className="text-button" onClick={() => ignoreMutation.mutate()}>
                {t("actions.ignore")}
              </button>
            </div>
            <section className="panel subpanel">
              <h4>{t("inbox.evidence")}</h4>
              <pre>{JSON.stringify(selectedDraft.evidence, null, 2)}</pre>
            </section>
            <section className="panel subpanel">
              <h4>{t("inbox.source")}</h4>
              <pre>{JSON.stringify(selectedDraft.traceability, null, 2)}</pre>
            </section>
          </div>
        ) : (
          <p className="muted-text">
            {draftsQuery.isPending ? t("inbox.loading") : hasDrafts ? t("inbox.reviewHint") : t("inbox.detailEmpty")}
          </p>
        )}
      </section>
      {scheduleOverlay ? (
        <ScheduleOptionsOverlay
          workItemId={scheduleOverlay.workItemId}
          options={scheduleOverlay.options}
          onClose={() => setScheduleOverlay(null)}
        />
      ) : null}
    </div>
  );

  function hydrate(draft: WorkItemDraft) {
    setSelectedDraft(draft);
    setTitle(String(draft.title.value));
    setKind(draft.candidate_kind);
    const hardDeadline = draft.time.hard_deadline as { value?: string } | null | undefined;
    setDeadlineAt(hardDeadline?.value ? hardDeadline.value.slice(0, 16) : "");
    setDuration(Number(draft.duration.estimated_min ?? 60));
  }
}
